from flask import Blueprint, request, redirect, url_for, render_template, session, jsonify, make_response, flash
from limiter import limiter  # Import the limiter instance
from extensions import socketio
import os
from database.auth_db import upsert_auth
from database.user_db import authenticate_user, User, db_session, find_user_by_username, find_user_by_email  # Import the function
import re
from utils.session import check_session_validity
import secrets
from utils.logging import get_logger
from services.broker_credential_service import broker_credential_manager
from services.credential_injection_service import credential_injector
from services.credential_exceptions import (
    CredentialError, BrokerNotSupportedError, CredentialValidationError,
    MissingRequiredFieldError, InvalidCredentialFormatError, CredentialNotFoundError,
    CredentialInjectionError, SessionIsolationError, CredentialStorageError
)

# Initialize logger
logger = get_logger(__name__)

# Access environment variables
LOGIN_RATE_LIMIT_MIN = os.getenv("LOGIN_RATE_LIMIT_MIN", "5 per minute")
LOGIN_RATE_LIMIT_HOUR = os.getenv("LOGIN_RATE_LIMIT_HOUR", "25 per hour")
RESET_RATE_LIMIT = "3 per hour"  # More restrictive rate limit for password reset

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')

@auth_bp.errorhandler(429)
def ratelimit_handler(e):
    return jsonify(error="Rate limit exceeded"), 429

@auth_bp.route('/login', methods=['GET', 'POST'])
@limiter.limit(LOGIN_RATE_LIMIT_MIN)
@limiter.limit(LOGIN_RATE_LIMIT_HOUR)
def login():
    # Allow login even if no users exist (they can register via /setup)
    # Only redirect to setup if specifically no admin user exists and no users at all
    from database.user_db import User, db_session
    user_count = db_session.query(User).count()
    if user_count == 0:
        return redirect(url_for('core_bp.setup'))

    if 'user' in session:
            return redirect(url_for('auth.broker_login'))
    
    if session.get('logged_in'):
        return redirect(url_for('dashboard_bp.dashboard'))

    if request.method == 'GET':
        return render_template('login.html')
    elif request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        if authenticate_user(username, password):
            session['user'] = username  # Set the username in the session
            logger.info(f"Login success for user: {username}")
            # Redirect to broker login without marking as fully logged in
            return redirect(url_for('auth.broker_login'))
        else:
            flash('Invalid credentials. Please try again.', 'error')
            return render_template('login.html')

@auth_bp.route('/broker', methods=['GET', 'POST'])
@limiter.limit(LOGIN_RATE_LIMIT_MIN)
@limiter.limit(LOGIN_RATE_LIMIT_HOUR)
def broker_login():
    if session.get('logged_in'):
        return redirect(url_for('dashboard_bp.dashboard'))
    if request.method == 'GET':
        if 'user' not in session:
            return redirect(url_for('auth.login'))
            
        # Get broker configuration (already validated at startup)
        # Get user information from database
        username = session['user']
        user = User.query.filter_by(username=username).first()
        if not user:
            logger.error(f"User {username} not found in database")
            return redirect(url_for('auth.login'))
        
        # Get user's selected broker from database
        selected_broker = broker_credential_manager.get_user_broker(user.id)
        if not selected_broker:
            logger.error(f"No broker selected for user {username}")
            flash('No broker configured. Please contact administrator.', 'error')
            return redirect(url_for('auth.login'))
        
        # Get user's broker credentials from database with comprehensive error handling
        try:
            credentials = broker_credential_manager.get_credentials(user.id, selected_broker)
        except CredentialNotFoundError:
            logger.error(f"No credentials found for user {username} and broker {selected_broker}")
            flash('Broker credentials not found. Please update your credentials in your profile.', 'error')
            return redirect(url_for('auth.login'))
        except CredentialStorageError as e:
            logger.error(f"Database error retrieving credentials for user {username}: {e}")
            flash('Error accessing broker credentials. Please try again or contact support.', 'error')
            return redirect(url_for('auth.login'))
        except Exception as e:
            logger.error(f"Unexpected error retrieving credentials for user {username}: {e}")
            flash('An unexpected error occurred. Please try again.', 'error')
            return redirect(url_for('auth.login'))
        
        # Ensure session isolation before injecting credentials
        try:
            if not credential_injector.ensure_session_isolation(user.id):
                logger.warning(f"Session isolation issue detected for user {username}")
                flash('Session security issue detected. Please try logging in again.', 'warning')
        except SessionIsolationError as e:
            logger.error(f"Critical session isolation violation for user {username}: {e}")
            flash('Security violation detected. Please log in again.', 'error')
            return redirect(url_for('auth.login'))
        
        # Inject credentials into environment for this session
        try:
            success = credential_injector.inject_credentials_for_user(user.id, selected_broker)
            if not success:
                logger.error(f"Failed to inject credentials for user {username}")
                flash('Failed to load broker credentials. Please try again.', 'error')
                return redirect(url_for('auth.login'))
        except CredentialInjectionError as e:
            logger.error(f"Credential injection failed for user {username}: {e}")
            flash('Failed to prepare broker authentication. Please try again.', 'error')
            return redirect(url_for('auth.login'))
        except Exception as e:
            logger.error(f"Unexpected error during credential injection for user {username}: {e}")
            flash('An unexpected error occurred during authentication setup. Please try again.', 'error')
            return redirect(url_for('auth.login'))
        
        # Store broker info in session for later use
        session['broker_name'] = selected_broker
        session['user_id'] = user.id
        
        # Import mask function for credential security
        from utils.auth_utils import mask_api_credential
        
        # Get credentials for display (masked)
        api_key = credentials.get('api_key', '')
        api_secret = credentials.get('api_secret', '')
        redirect_url = credentials.get('redirect_url', '')
            
        return render_template('broker.html', 
                             broker_api_key=api_key,  # Keep original for OAuth redirects
                             broker_api_key_masked=mask_api_credential(api_key),
                             broker_api_secret=api_secret,  # Keep original for OAuth redirects  
                             broker_api_secret_masked=mask_api_credential(api_secret),
                             redirect_url=redirect_url,
                             broker_name=selected_broker)

@auth_bp.route('/reset-password', methods=['GET', 'POST'])
@limiter.limit(RESET_RATE_LIMIT)  # More restrictive rate limit for password reset
def reset_password():
    if request.method == 'GET':
        return render_template('reset_password.html', email_sent=False)
    
    step = request.form.get('step')
    
    if step == 'email':
        email = request.form.get('email')
        user = find_user_by_email(email)
        
        # Always show the same response to prevent user enumeration
        if user:
            session['reset_email'] = email
        
        # Show success message regardless of whether email exists
        return render_template('reset_password.html', 
                             email_sent=True, 
                             totp_verified=False,
                             email=email)
            
    elif step == 'totp':
        email = request.form.get('email')
        totp_code = request.form.get('totp_code')
        user = find_user_by_email(email)
        
        if user and user.verify_totp(totp_code):
            # Generate a secure token for the password reset
            token = secrets.token_urlsafe(32)
            session['reset_token'] = token
            session['reset_email'] = email
            
            return render_template('reset_password.html',
                                 email_sent=True,
                                 totp_verified=True,
                                 email=email,
                                 token=token)
        else:
            flash('Invalid TOTP code. Please try again.', 'error')
            return render_template('reset_password.html',
                                 email_sent=True,
                                 totp_verified=False,
                                 email=email)
            
    elif step == 'password':
        email = request.form.get('email')
        token = request.form.get('token')
        password = request.form.get('password')
        
        # Verify token from session
        if token != session.get('reset_token') or email != session.get('reset_email'):
            flash('Invalid or expired reset token.', 'error')
            return redirect(url_for('auth.reset_password'))
        
        user = find_user_by_email(email)
        if user:
            user.set_password(password)
            db_session.commit()
            
            # Clear reset session data and regenerate session ID for security
            session.pop('reset_token', None)
            session.pop('reset_email', None)
            session.regenerate()
            
            flash('Your password has been reset successfully.', 'success')
            return redirect(url_for('auth.login'))
        else:
            flash('Error resetting password.', 'error')
            return redirect(url_for('auth.reset_password'))
    
    return render_template('reset_password.html', email_sent=False)

@auth_bp.route('/change', methods=['GET', 'POST'])
@check_session_validity
def change_password():
    if 'user' not in session:
        # If the user is not logged in, redirect to login page
        flash('You must be logged in to change your password.', 'warning')
        return redirect(url_for('auth.login'))

    if request.method == 'POST':
        username = session['user']
        old_password = request.form['old_password']
        new_password = request.form['new_password']
        confirm_password = request.form['confirm_password']

        user = User.query.filter_by(username=username).first()

        if user and user.check_password(old_password):
            if new_password == confirm_password:
                # Here, you should also ensure the new password meets your policy before updating
                user.set_password(new_password)
                db_session.commit()
                # Use flash to notify the user of success
                flash('Your password has been changed successfully.', 'success')
                # Redirect to a page where the user can see this confirmation, or stay on the same page
                return redirect(url_for('auth.change_password'))
            else:
                flash('New password and confirm password do not match.', 'error')
        else:
            flash('Old Password is incorrect.', 'error')
            # Optionally, redirect to the same page to let the user try again
            return redirect(url_for('auth.change_password'))

    return render_template('profile.html', username=session['user'])

@auth_bp.route('/profile', methods=['GET'])
@check_session_validity
def profile():
    """Display user profile page"""
    if 'user' not in session:
        flash('You must be logged in to view your profile.', 'warning')
        return redirect(url_for('auth.login'))
    
    username = session['user']
    user = User.query.filter_by(username=username).first()
    if not user:
        flash('User not found.', 'error')
        return redirect(url_for('auth.login'))
    
    return render_template('profile.html', username=username, user=user)

@auth_bp.route('/broker-credentials', methods=['GET', 'POST'])
@check_session_validity
def manage_broker_credentials():
    """Manage user's broker credentials"""
    if 'user' not in session:
        flash('You must be logged in to manage broker credentials.', 'warning')
        return redirect(url_for('auth.login'))
    
    username = session['user']
    user = User.query.filter_by(username=username).first()
    if not user:
        flash('User not found.', 'error')
        return redirect(url_for('auth.login'))
    
    if request.method == 'GET':
        # Get user's current broker and credentials
        current_broker = broker_credential_manager.get_user_broker(user.id)
        current_credentials = {}
        
        if current_broker:
            credentials = broker_credential_manager.get_credentials(user.id, current_broker)
            if credentials:
                # Mask sensitive credentials for display
                from utils.auth_utils import mask_api_credential
                current_credentials = {
                    key: mask_api_credential(value) if key in ['api_key', 'api_secret', 'access_token', 'password', 'secret_key', 'app_secret', 'client_secret'] else value
                    for key, value in credentials.items()
                }
        
        # Get all supported brokers
        supported_brokers = broker_credential_manager.get_supported_brokers()
        
        # Get broker configuration for form fields
        broker_configs = broker_credential_manager.get_broker_configuration()
        
        return render_template('broker_credentials.html',
                             username=username,
                             current_broker=current_broker,
                             current_credentials=current_credentials,
                             supported_brokers=supported_brokers,
                             broker_configs=broker_configs)
    
    elif request.method == 'POST':
        broker_name = request.form.get('broker_name')
        if not broker_name:
            flash('Please select a broker.', 'error')
            return redirect(url_for('auth.manage_broker_credentials'))
        
        # Get broker configuration
        broker_config = broker_credential_manager.get_broker_configuration(broker_name)
        if not broker_config:
            flash('Invalid broker selected.', 'error')
            return redirect(url_for('auth.manage_broker_credentials'))
        
        # Collect credentials from form
        credentials = {}
        all_fields = broker_config['required_fields'] + broker_config['optional_fields']
        
        for field in all_fields:
            value = request.form.get(field, '').strip()
            if value:
                credentials[field] = value
        
        # Validate and store credentials with comprehensive error handling
        try:
            # Validate credentials (this will raise exceptions for validation errors)
            broker_credential_manager.validate_credentials(broker_name, credentials)
            
            # Store credentials (this will also raise exceptions for storage errors)
            success = broker_credential_manager.store_credentials(user.id, broker_name, credentials)
            
            if success:
                flash(f'Broker credentials for {broker_config["display_name"]} updated successfully!', 'success')
                logger.info(f"User {username} updated broker credentials for {broker_name}")
            else:
                # This shouldn't happen with the new implementation, but keep as fallback
                flash('Failed to update broker credentials. Please try again.', 'error')
                logger.error(f"Unexpected failure updating broker credentials for user {username} and broker {broker_name}")
                
        except BrokerNotSupportedError as e:
            logger.error(f"Unsupported broker selected by user {username}: {e}")
            flash(f'Broker "{broker_name}" is not supported. Please select a different broker.', 'error')
            
        except MissingRequiredFieldError as e:
            logger.warning(f"Missing required fields for user {username}, broker {broker_name}: {e}")
            for field_error in e.details.get('validation_errors', []):
                flash(field_error, 'error')
            flash('Please fill in all required fields.', 'error')
            
        except InvalidCredentialFormatError as e:
            logger.warning(f"Invalid credential format for user {username}, broker {broker_name}: {e}")
            field_name = e.details.get('field_name', 'credential')
            expected_format = e.details.get('expected_format', 'valid format')
            flash(f'Invalid format for {field_name}: expected {expected_format}', 'error')
            
        except CredentialValidationError as e:
            logger.warning(f"Credential validation failed for user {username}, broker {broker_name}: {e}")
            for validation_error in e.details.get('validation_errors', []):
                flash(validation_error, 'error')
            if not e.details.get('validation_errors'):
                flash('Credential validation failed. Please check your input and try again.', 'error')
                
        except CredentialStorageError as e:
            logger.error(f"Credential storage failed for user {username}, broker {broker_name}: {e}")
            operation = e.details.get('operation', 'update')
            if 'integrity' in str(e).lower():
                flash('A database constraint was violated. Please check your input and try again.', 'error')
            else:
                flash(f'Failed to {operation} broker credentials due to a storage error. Please try again.', 'error')
                
        except CredentialError as e:
            logger.error(f"Credential error for user {username}, broker {broker_name}: {e}")
            flash(f'Credential error: {e.message}', 'error')
            
        except Exception as e:
            logger.error(f"Unexpected error updating broker credentials for user {username}, broker {broker_name}: {e}")
            flash('An unexpected error occurred while updating credentials. Please try again.', 'error')
        
        return redirect(url_for('auth.manage_broker_credentials'))

@auth_bp.route('/broker-credentials/delete', methods=['POST'])
@check_session_validity
def delete_broker_credentials():
    """Delete user's broker credentials"""
    if 'user' not in session:
        return jsonify({'error': 'Not authenticated'}), 401
    
    username = session['user']
    user = User.query.filter_by(username=username).first()
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    broker_name = request.json.get('broker_name')
    if not broker_name:
        return jsonify({'error': 'Broker name required'}), 400
    
    success = broker_credential_manager.delete_credentials(user.id, broker_name)
    if success:
        logger.info(f"User {username} deleted broker credentials for {broker_name}")
        return jsonify({'success': True, 'message': 'Broker credentials deleted successfully'})
    else:
        logger.error(f"Failed to delete broker credentials for user {username} and broker {broker_name}")
        return jsonify({'error': 'Failed to delete broker credentials'}), 500

@auth_bp.route('/register', methods=['GET', 'POST'])
@limiter.limit("10 per minute")  # Rate limit for registration
def register():
    """User registration endpoint"""
    # Redirect to dashboard if already logged in
    if session.get('logged_in'):
        return redirect(url_for('dashboard_bp.dashboard'))
    
    if request.method == 'GET':
        # Get supported brokers for the registration form
        try:
            supported_brokers = broker_credential_manager.get_supported_brokers()
            broker_configs = broker_credential_manager.get_broker_configuration()
            return render_template('register.html', 
                                 supported_brokers=supported_brokers,
                                 broker_configs=broker_configs)
        except Exception as e:
            logger.error(f"Error loading registration page: {e}")
            flash('Error loading registration page. Please try again.', 'error')
            return render_template('register.html', supported_brokers=[], broker_configs={})
    
    elif request.method == 'POST':
        try:
            # Extract basic user information
            username = request.form.get('username', '').strip()
            email = request.form.get('email', '').strip()
            password = request.form.get('password', '')
            confirm_password = request.form.get('confirm_password', '')
            broker_name = request.form.get('broker_name', '').strip()
            
            # Validate basic form fields
            if not username:
                flash('Username is required', 'error')
                return redirect(url_for('auth.register'))
            
            if not email:
                flash('Email is required', 'error')
                return redirect(url_for('auth.register'))
            
            if not password:
                flash('Password is required', 'error')
                return redirect(url_for('auth.register'))
            
            if password != confirm_password:
                flash('Passwords do not match', 'error')
                return redirect(url_for('auth.register'))
            
            # Check if user already exists
            existing_user = find_user_by_username(username)
            if existing_user:
                flash('Username already exists. Please choose a different username.', 'error')
                return redirect(url_for('auth.register'))
            
            existing_email = find_user_by_email(email)
            if existing_email:
                flash('Email already registered. Please use a different email or try logging in.', 'error')
                return redirect(url_for('auth.register'))
            
            # Validate broker selection
            if not broker_name:
                flash('Please select a broker', 'error')
                return redirect(url_for('auth.register'))
            
            # Get broker configuration and validate broker exists
            broker_config = broker_credential_manager.get_broker_configuration(broker_name)
            if not broker_config:
                flash('Invalid broker selected', 'error')
                return redirect(url_for('auth.register'))
            
            # Extract broker credentials from form
            credentials = {}
            all_fields = broker_config.get('required_fields', []) + broker_config.get('optional_fields', [])
            
            for field in all_fields:
                field_value = request.form.get(field, '').strip()
                if field_value:
                    credentials[field] = field_value
            
            # Validate broker credentials
            try:
                broker_credential_manager.validate_credentials(broker_name, credentials)
                logger.info(f"Broker credentials validated successfully for {broker_name}")
                
            except BrokerNotSupportedError as e:
                logger.error(f"Unsupported broker selected during registration: {e}")
                flash(f'Broker "{broker_name}" is not supported. Please select a different broker.', 'error')
                return redirect(url_for('auth.register'))
                
            except MissingRequiredFieldError as e:
                logger.warning(f"Missing required fields during registration for broker {broker_name}: {e}")
                for field_error in e.details.get('validation_errors', []):
                    flash(field_error, 'error')
                flash('Please fill in all required broker credential fields.', 'error')
                return redirect(url_for('auth.register'))
                
            except InvalidCredentialFormatError as e:
                logger.warning(f"Invalid credential format during registration for broker {broker_name}: {e}")
                field_name = e.details.get('field_name', 'credential')
                expected_format = e.details.get('expected_format', 'valid format')
                flash(f'Invalid format for {field_name}: expected {expected_format}', 'error')
                return redirect(url_for('auth.register'))
                
            except CredentialValidationError as e:
                logger.warning(f"Credential validation failed during registration for broker {broker_name}: {e}")
                for validation_error in e.details.get('validation_errors', []):
                    flash(validation_error, 'error')
                if not e.details.get('validation_errors'):
                    flash('Broker credential validation failed. Please check your input and try again.', 'error')
                return redirect(url_for('auth.register'))
                
            except CredentialError as e:
                logger.error(f"Credential error during registration: {e}")
                flash(f'Credential error: {e.message}', 'error')
                return redirect(url_for('auth.register'))
                
            except Exception as e:
                logger.error(f"Unexpected error during credential validation: {e}")
                flash('An unexpected error occurred during credential validation. Please try again.', 'error')
                return redirect(url_for('auth.register'))
            
            # Create the new user (regular user, not admin)
            from database.user_db import add_user, User, db_session
            
            user = add_user(username, email, password, is_admin=False)
            if not user:
                logger.error(f"Failed to create user {username} - user may already exist")
                flash('User already exists or an error occurred during user creation', 'error')
                return redirect(url_for('auth.register'))
            
            logger.info(f"New user {username} created successfully with ID {user.id}")
            
            # Store broker credentials for the user
            try:
                credential_stored = broker_credential_manager.store_credentials(user.id, broker_name, credentials)
                if credential_stored:
                    logger.info(f"Broker credentials stored successfully for user {username} with broker {broker_name}")
                else:
                    raise CredentialStorageError("store", user.id, broker_name, "Unknown storage failure")
                    
            except CredentialStorageError as e:
                logger.error(f"Failed to store broker credentials for user {username}: {e}")
                flash('Failed to store broker credentials. Please try again.', 'error')
                
                # Clean up the created user if credential storage fails
                try:
                    db_session.delete(user)
                    db_session.commit()
                    logger.info(f"Cleaned up user {username} due to credential storage failure")
                except Exception as cleanup_error:
                    logger.error(f"Failed to cleanup user after credential storage failure: {cleanup_error}")
                    flash('Warning: User was created but credential storage failed. Please contact administrator.', 'warning')
                
                return redirect(url_for('auth.register'))
                
            except CredentialError as e:
                logger.error(f"Credential error storing credentials for user {username}: {e}")
                flash(f'Failed to store credentials: {e.message}', 'error')
                
                # Clean up the created user
                try:
                    db_session.delete(user)
                    db_session.commit()
                    logger.info(f"Cleaned up user {username} due to credential error")
                except Exception as cleanup_error:
                    logger.error(f"Failed to cleanup user after credential error: {cleanup_error}")
                
                return redirect(url_for('auth.register'))
                
            except Exception as e:
                logger.error(f"Unexpected error storing broker credentials for user {username}: {e}")
                flash('An unexpected error occurred while storing credentials. Please try again.', 'error')
                
                # Clean up the created user
                try:
                    db_session.delete(user)
                    db_session.commit()
                    logger.info(f"Cleaned up user {username} due to unexpected error")
                except Exception as cleanup_error:
                    logger.error(f"Failed to cleanup user after unexpected error: {cleanup_error}")
                
                return redirect(url_for('auth.register'))
            
            # Automatically generate and save API key
            try:
                from blueprints.apikey import generate_api_key
                from database.auth_db import upsert_api_key
                
                api_key = generate_api_key()
                key_id = upsert_api_key(username, api_key)
                if not key_id:
                    logger.error(f"Failed to create API key for user {username}")
                    flash('Warning: API key creation failed, but user was created successfully', 'warning')
                else:
                    logger.info(f"API key created successfully for user {username}")
            except Exception as api_error:
                logger.error(f"Error creating API key for user {username}: {api_error}")
                flash('Warning: API key creation failed, but user was created successfully', 'warning')
            
            # Generate TOTP QR code for password reset
            try:
                import qrcode
                import io
                import base64
                
                qr = qrcode.QRCode(version=1, box_size=10, border=5)
                qr.add_data(user.get_totp_uri())
                qr.make(fit=True)
                
                # Create QR code image
                img_buffer = io.BytesIO()
                qr.make_image(fill_color="black", back_color="white").save(img_buffer, format='PNG')
                qr_code = base64.b64encode(img_buffer.getvalue()).decode()
                
                # Store TOTP setup in session temporarily for the next step
                session['totp_setup'] = True
                session['username'] = username
                
                logger.info(f"TOTP setup initiated for user {username}")
                
                # Show TOTP setup page after successful registration
                return render_template('totp_setup.html', 
                                     qr_code=qr_code,
                                     secret=user.totp_secret,
                                     registration_success=True)
                                     
            except Exception as qr_error:
                logger.error(f"Error generating TOTP QR code for user {username}: {qr_error}")
                flash('User created successfully, but TOTP setup failed. Please contact administrator.', 'warning')
                return redirect(url_for('auth.login'))
                
        except Exception as e:
            logger.error(f"Unexpected error during user registration: {e}")
            flash('An unexpected error occurred during registration. Please try again.', 'error')
            return redirect(url_for('auth.register'))

@auth_bp.route('/logout', methods=['GET', 'POST'])
def logout():
    if session.get('logged_in'):
        username = session['user']
        
        #writing to database      
        inserted_id = upsert_auth(username, "", "", revoke=True)
        if inserted_id is not None:
            logger.info(f"Database Upserted record with ID: {inserted_id}")
            logger.info(f'Auth Revoked in the Database for user: {username}')
        else:
            logger.error(f"Failed to upsert auth token for user: {username}")
        
        # Clean up any temporary credentials for this user
        try:
            user = User.query.filter_by(username=username).first()
            if user:
                cleaned_sessions = credential_injector.cleanup_all_user_sessions(user.id)
                logger.info(f"Cleaned up {cleaned_sessions} credential sessions for user {username}")
            else:
                credential_injector.clear_temporary_credentials()
                logger.info(f"Cleaned up temporary credentials for user {username}")
        except Exception as e:
            logger.warning(f"Failed to clean up temporary credentials during logout: {e}")
        
        # Remove tokens and user information from session
        session.pop('user', None)  # Remove 'user' from session if exists
        session.pop('broker', None)  # Remove 'broker' from session if exists
        session.pop('broker_name', None)  # Remove 'broker_name' from session if exists
        session.pop('user_id', None)  # Remove 'user_id' from session if exists
        session.pop('logged_in', None)

    # Redirect to login page after logout
    return redirect(url_for('auth.login'))
