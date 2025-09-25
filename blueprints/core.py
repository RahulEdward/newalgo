from flask import Blueprint, render_template, redirect, request, url_for, session, flash
from database.user_db import add_user, find_user_by_username
from utils.session import invalidate_session_if_invalid
from blueprints.apikey import generate_api_key
from database.auth_db import upsert_api_key
from services.broker_credential_service import broker_credential_manager
from services.credential_exceptions import (
    CredentialError, BrokerNotSupportedError, CredentialValidationError,
    MissingRequiredFieldError, InvalidCredentialFormatError, CredentialStorageError
)
from utils.logging import get_logger
import qrcode
import io
import base64

logger = get_logger(__name__)

core_bp = Blueprint('core_bp', __name__)

@core_bp.route('/')
@invalidate_session_if_invalid
def home():
    return render_template('index.html')

@core_bp.route('/download')
@invalidate_session_if_invalid
def download():
    return render_template('download.html')



@core_bp.route('/setup', methods=['GET', 'POST'])
def setup():
    # Allow setup page for multi-user registration
    # Only redirect to login if user is already logged in
    if session.get('logged_in'):
        return redirect(url_for('dashboard_bp.dashboard'))

    if request.method == 'POST':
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
                return redirect(url_for('core_bp.setup'))
            
            if not email:
                flash('Email is required', 'error')
                return redirect(url_for('core_bp.setup'))
            
            if not password:
                flash('Password is required', 'error')
                return redirect(url_for('core_bp.setup'))
            
            if password != confirm_password:
                flash('Passwords do not match', 'error')
                return redirect(url_for('core_bp.setup'))
            
            # Validate broker selection
            if not broker_name:
                flash('Please select a broker', 'error')
                return redirect(url_for('core_bp.setup'))
            
            # Get broker configuration and validate broker exists
            broker_config = broker_credential_manager.get_broker_configuration(broker_name)
            if not broker_config:
                flash('Invalid broker selected', 'error')
                return redirect(url_for('core_bp.setup'))
            
            # Extract broker credentials from form
            credentials = {}
            all_fields = broker_config.get('required_fields', []) + broker_config.get('optional_fields', [])
            
            for field in all_fields:
                field_value = request.form.get(field, '').strip()
                if field_value:
                    credentials[field] = field_value
            
            # Validate and store broker credentials with comprehensive error handling
            try:
                # Validate broker credentials against schema (this will raise exceptions for validation errors)
                broker_credential_manager.validate_credentials(broker_name, credentials)
                logger.info(f"Broker credentials validated successfully for {broker_name}")
                
            except BrokerNotSupportedError as e:
                logger.error(f"Unsupported broker selected during setup: {e}")
                flash(f'Broker "{broker_name}" is not supported. Please select a different broker.', 'error')
                return redirect(url_for('core_bp.setup'))
                
            except MissingRequiredFieldError as e:
                logger.warning(f"Missing required fields during setup for broker {broker_name}: {e}")
                for field_error in e.details.get('validation_errors', []):
                    flash(field_error, 'error')
                flash('Please fill in all required broker credential fields.', 'error')
                return redirect(url_for('core_bp.setup'))
                
            except InvalidCredentialFormatError as e:
                logger.warning(f"Invalid credential format during setup for broker {broker_name}: {e}")
                field_name = e.details.get('field_name', 'credential')
                expected_format = e.details.get('expected_format', 'valid format')
                flash(f'Invalid format for {field_name}: expected {expected_format}', 'error')
                return redirect(url_for('core_bp.setup'))
                
            except CredentialValidationError as e:
                logger.warning(f"Credential validation failed during setup for broker {broker_name}: {e}")
                for validation_error in e.details.get('validation_errors', []):
                    flash(validation_error, 'error')
                if not e.details.get('validation_errors'):
                    flash('Broker credential validation failed. Please check your input and try again.', 'error')
                return redirect(url_for('core_bp.setup'))
                
            except CredentialError as e:
                logger.error(f"Credential error during setup: {e}")
                flash(f'Credential error: {e.message}', 'error')
                return redirect(url_for('core_bp.setup'))
                
            except Exception as e:
                logger.error(f"Unexpected error during credential validation: {e}")
                flash('An unexpected error occurred during credential validation. Please try again.', 'error')
                return redirect(url_for('core_bp.setup'))
            
            # Create the new user (first user becomes admin)
            from database.user_db import User, db_session
            user_count = db_session.query(User).count()
            is_first_user = user_count == 0
            
            user = add_user(username, email, password, is_admin=is_first_user)
            if not user:
                logger.error(f"Failed to create user {username} - user may already exist")
                flash('User already exists or an error occurred during user creation', 'error')
                return redirect(url_for('core_bp.setup'))
            
            user_type = "admin" if is_first_user else "regular"
            logger.info(f"New {user_type} user {username} created successfully with ID {user.id}")
            
            # Store broker credentials for the user
            try:
                credential_stored = broker_credential_manager.store_credentials(user.id, broker_name, credentials)
                if credential_stored:
                    logger.info(f"Broker credentials stored successfully for user {username} with broker {broker_name}")
                else:
                    # This shouldn't happen with the new implementation, but keep as fallback
                    raise CredentialStorageError("store", user.id, broker_name, "Unknown storage failure")
                    
            except CredentialStorageError as e:
                logger.error(f"Failed to store broker credentials for user {username}: {e}")
                flash('Failed to store broker credentials. Please try again.', 'error')
                
                # Clean up the created user if credential storage fails
                try:
                    from database.user_db import db_session
                    db_session.delete(user)
                    db_session.commit()
                    logger.info(f"Cleaned up user {username} due to credential storage failure")
                except Exception as cleanup_error:
                    logger.error(f"Failed to cleanup user after credential storage failure: {cleanup_error}")
                    flash('Warning: User was created but credential storage failed. Please contact administrator.', 'warning')
                
                return redirect(url_for('core_bp.setup'))
                
            except CredentialError as e:
                logger.error(f"Credential error storing credentials for user {username}: {e}")
                flash(f'Failed to store credentials: {e.message}', 'error')
                
                # Clean up the created user
                try:
                    from database.user_db import db_session
                    db_session.delete(user)
                    db_session.commit()
                    logger.info(f"Cleaned up user {username} due to credential error")
                except Exception as cleanup_error:
                    logger.error(f"Failed to cleanup user after credential error: {cleanup_error}")
                
                return redirect(url_for('core_bp.setup'))
                
            except Exception as e:
                logger.error(f"Unexpected error storing broker credentials for user {username}: {e}")
                flash('An unexpected error occurred while storing credentials. Please try again.', 'error')
                
                # Clean up the created user
                try:
                    from database.user_db import db_session
                    db_session.delete(user)
                    db_session.commit()
                    logger.info(f"Cleaned up user {username} due to unexpected error")
                except Exception as cleanup_error:
                    logger.error(f"Failed to cleanup user after unexpected error: {cleanup_error}")
                
                return redirect(url_for('core_bp.setup'))
            
            # Automatically generate and save API key
            try:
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
                
                # Maintain existing TOTP setup flow after registration
                return render_template('totp_setup.html', 
                                     qr_code=qr_code,
                                     secret=user.totp_secret)
                                     
            except Exception as qr_error:
                logger.error(f"Error generating TOTP QR code for user {username}: {qr_error}")
                flash('User created successfully, but TOTP setup failed. Please contact administrator.', 'warning')
                return redirect(url_for('auth.login'))
                
        except Exception as e:
            logger.error(f"Unexpected error during user registration: {e}")
            flash('An unexpected error occurred during registration. Please try again.', 'error')
            return redirect(url_for('core_bp.setup'))
            
    # GET request - render the setup form
    try:
        # Get supported brokers for the dropdown
        supported_brokers = broker_credential_manager.get_supported_brokers()
        return render_template('setup.html', supported_brokers=supported_brokers)
    except Exception as e:
        logger.error(f"Error loading setup page: {e}")
        flash('Error loading setup page. Please try again.', 'error')
        return render_template('setup.html', supported_brokers=[])
