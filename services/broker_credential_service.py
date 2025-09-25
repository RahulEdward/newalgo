# services/broker_credential_service.py

import os
import json
import base64
import re
from typing import Dict, Optional, List, Any
from sqlalchemy.exc import IntegrityError
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from database.user_db import db_session, UserBrokerCredentials, User
from utils.logging import get_logger
from services.credential_exceptions import (
    CredentialError, BrokerNotSupportedError, CredentialValidationError,
    MissingRequiredFieldError, InvalidCredentialFormatError, CredentialEncryptionError,
    CredentialStorageError, CredentialNotFoundError, BrokerCredentialConfigError
)

logger = get_logger(__name__)

class BrokerCredentialManager:
    """
    Manages broker credentials for users with encryption/decryption capabilities.
    Provides CRUD operations for user-specific broker credentials.
    """
    
    def __init__(self):
        self.pepper = os.getenv('API_KEY_PEPPER', 'default-pepper-change-in-production')
        self.fernet = self._get_encryption_key()
        self.broker_config = self._load_broker_configuration()
    
    def _get_encryption_key(self) -> Fernet:
        """Generate a Fernet key from the pepper for credential encryption"""
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=b'broker_credentials_salt',
            iterations=100000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(self.pepper.encode()))
        return Fernet(key)
    
    def _load_broker_configuration(self) -> Dict[str, Dict[str, Any]]:
        """Load broker configuration schema for all supported brokers"""
        return {
            "zerodha": {
                "required_fields": ["api_key", "api_secret"],
                "optional_fields": ["redirect_url"],
                "display_name": "Zerodha"
            },
            "angel": {
                "required_fields": ["api_key", "client_id"],
                "optional_fields": ["redirect_url"],
                "display_name": "Angel One"
            },
            "upstox": {
                "required_fields": ["api_key", "api_secret", "redirect_url"],
                "optional_fields": [],
                "display_name": "Upstox"
            },
            "dhan": {
                "required_fields": ["client_id", "access_token"],
                "optional_fields": ["redirect_url"],
                "display_name": "Dhan"
            },
            "dhan_sandbox": {
                "required_fields": ["client_id", "access_token"],
                "optional_fields": ["redirect_url"],
                "display_name": "Dhan Sandbox"
            },
            "fyers": {
                "required_fields": ["app_id", "secret_key", "redirect_url"],
                "optional_fields": [],
                "display_name": "Fyers"
            },
            "aliceblue": {
                "required_fields": ["user_id", "api_key"],
                "optional_fields": ["redirect_url"],
                "display_name": "Alice Blue"
            },
            "fivepaisa": {
                "required_fields": ["app_name", "app_source", "user_id", "password", "user_key", "encryption_key"],
                "optional_fields": ["redirect_url"],
                "display_name": "5Paisa"
            },
            "fivepaisaxts": {
                "required_fields": ["app_key", "secret_key", "source"],
                "optional_fields": ["redirect_url"],
                "display_name": "5Paisa XTS"
            },
            "kotak": {
                "required_fields": ["consumer_key", "access_token", "consumer_secret"],
                "optional_fields": ["redirect_url"],
                "display_name": "Kotak Securities"
            },
            "shoonya": {
                "required_fields": ["user_id", "password", "factor2", "vc", "app_key", "imei"],
                "optional_fields": ["redirect_url"],
                "display_name": "Shoonya"
            },
            "firstock": {
                "required_fields": ["user_id", "password", "pan", "dob"],
                "optional_fields": ["redirect_url"],
                "display_name": "Firstock"
            },
            "flattrade": {
                "required_fields": ["api_key", "api_secret", "redirect_url"],
                "optional_fields": [],
                "display_name": "Flattrade"
            },
            "zebu": {
                "required_fields": ["user_id", "password", "api_key"],
                "optional_fields": ["redirect_url"],
                "display_name": "Zebu"
            },
            "tradejini": {
                "required_fields": ["user_id", "password", "api_key"],
                "optional_fields": ["redirect_url"],
                "display_name": "Trade Jini"
            },
            "paytm": {
                "required_fields": ["api_key", "api_secret", "redirect_url"],
                "optional_fields": [],
                "display_name": "Paytm Money"
            },
            "compositedge": {
                "required_fields": ["api_key", "api_secret", "redirect_url"],
                "optional_fields": [],
                "display_name": "Composite Edge"
            },
            "groww": {
                "required_fields": ["api_key", "api_secret"],
                "optional_fields": ["redirect_url"],
                "display_name": "Groww"
            },
            "iifl": {
                "required_fields": ["app_key", "app_secret", "redirect_url"],
                "optional_fields": [],
                "display_name": "IIFL Securities"
            },
            "ibulls": {
                "required_fields": ["app_key", "app_secret"],
                "optional_fields": ["redirect_url"],
                "display_name": "Indiabulls"
            },
            "indmoney": {
                "required_fields": ["client_id", "client_secret"],
                "optional_fields": ["redirect_url"],
                "display_name": "INDmoney"
            },
            "wisdom": {
                "required_fields": ["api_key", "api_secret", "client_id"],
                "optional_fields": ["redirect_url"],
                "display_name": "Wisdom Capital"
            },
            "pocketful": {
                "required_fields": ["client_id", "client_secret", "redirect_url"],
                "optional_fields": [],
                "display_name": "Pocketful"
            }
        }
    
    def encrypt_credential(self, value: str, field_name: str = None) -> str:
        """
        Encrypt credential value using Fernet encryption
        
        Args:
            value: The credential value to encrypt
            field_name: Optional field name for error reporting
            
        Returns:
            str: Encrypted credential value
            
        Raises:
            CredentialEncryptionError: If encryption fails
        """
        if not value:
            return ""
        
        try:
            return self.fernet.encrypt(value.encode()).decode()
        except Exception as e:
            logger.error(f"Error encrypting credential{' for field ' + field_name if field_name else ''}: {e}")
            raise CredentialEncryptionError('encryption', field_name, str(e))
    
    def decrypt_credential(self, encrypted_value: str, field_name: str = None) -> str:
        """
        Decrypt credential value using Fernet encryption
        
        Args:
            encrypted_value: The encrypted credential value
            field_name: Optional field name for error reporting
            
        Returns:
            str: Decrypted credential value
            
        Raises:
            CredentialEncryptionError: If decryption fails
        """
        if not encrypted_value:
            return ""
        
        try:
            return self.fernet.decrypt(encrypted_value.encode()).decode()
        except InvalidToken as e:
            logger.error(f"Invalid token when decrypting credential{' for field ' + field_name if field_name else ''}: {e}")
            raise CredentialEncryptionError('decryption', field_name, 'Invalid encryption token')
        except Exception as e:
            logger.error(f"Error decrypting credential{' for field ' + field_name if field_name else ''}: {e}")
            raise CredentialEncryptionError('decryption', field_name, str(e))
    
    def store_credentials(self, user_id: int, broker_name: str, credentials: Dict[str, str]) -> bool:
        """
        Store encrypted broker credentials for a user with comprehensive error handling
        
        Args:
            user_id: User ID
            broker_name: Name of the broker
            credentials: Dictionary of credential key-value pairs
            
        Returns:
            bool: True if successful, False otherwise
            
        Raises:
            BrokerNotSupportedError: If broker is not supported
            CredentialValidationError: If credential validation fails
            CredentialStorageError: If storage operation fails
        """
        try:
            # Log the storage attempt with credential field summary (without sensitive data)
            credential_fields = list(credentials.keys())
            logger.info(f"Attempting to store credentials for user {user_id} and broker {broker_name} with fields: {credential_fields}")
            
            # Validate credentials first (this will raise appropriate exceptions)
            self.validate_credentials(broker_name, credentials)
            logger.debug(f"Credential validation passed for user {user_id} and broker {broker_name}")
            
            # Check if credentials already exist
            existing_cred = db_session.query(UserBrokerCredentials).filter_by(
                user_id=user_id, broker_name=broker_name
            ).first()
            
            operation = "update" if existing_cred else "create"
            
            try:
                if existing_cred:
                    # Update existing credentials
                    self._update_existing_credentials(existing_cred, credentials)
                    logger.info(f"Updated existing credentials for user {user_id} and broker {broker_name}")
                else:
                    # Create new credentials
                    new_cred = self._create_new_credentials(user_id, broker_name, credentials)
                    db_session.add(new_cred)
                    logger.info(f"Created new credentials for user {user_id} and broker {broker_name}")
                
                # Update user's selected broker
                user = db_session.query(User).filter_by(id=user_id).first()
                if user:
                    user.selected_broker = broker_name
                    logger.debug(f"Updated selected broker for user {user_id} to {broker_name}")
                else:
                    logger.warning(f"User {user_id} not found when updating selected broker")
                
                # Commit the transaction
                db_session.commit()
                logger.info(f"Successfully {operation}d credentials for user {user_id} and broker {broker_name}")
                return True
                
            except CredentialEncryptionError:
                # Re-raise encryption errors
                db_session.rollback()
                raise
            except IntegrityError as e:
                db_session.rollback()
                logger.error(f"Database integrity error during credential storage: {e}")
                raise CredentialStorageError(operation, user_id, broker_name, f"Database integrity constraint violation: {str(e)}")
            except Exception as e:
                db_session.rollback()
                logger.error(f"Unexpected error during credential storage: {e}")
                raise CredentialStorageError(operation, user_id, broker_name, str(e))
                
        except (BrokerNotSupportedError, CredentialValidationError, CredentialEncryptionError, CredentialStorageError):
            # Re-raise our custom exceptions
            raise
        except Exception as e:
            logger.error(f"Unexpected error in store_credentials: {e}")
            raise CredentialStorageError("store", user_id, broker_name, str(e))
    
    def _update_existing_credentials(self, existing_cred: UserBrokerCredentials, credentials: Dict[str, str]) -> None:
        """
        Update existing credential record with new values
        
        Args:
            existing_cred: Existing UserBrokerCredentials record
            credentials: New credential values
        """
        try:
            # Update standard fields
            existing_cred.api_key_encrypted = self.encrypt_credential(credentials.get('api_key', ''), 'api_key')
            existing_cred.api_secret_encrypted = self.encrypt_credential(credentials.get('api_secret', ''), 'api_secret')
            existing_cred.client_id_encrypted = self.encrypt_credential(credentials.get('client_id', ''), 'client_id')
            existing_cred.redirect_url = credentials.get('redirect_url', '')
            
            # Store additional broker-specific fields as JSON
            additional_config = {}
            for key, value in credentials.items():
                if key not in ['api_key', 'api_secret', 'client_id', 'redirect_url'] and value:
                    additional_config[key] = self.encrypt_credential(value, key)
            
            existing_cred.additional_config = json.dumps(additional_config) if additional_config else None
            
        except CredentialEncryptionError:
            # Re-raise encryption errors
            raise
        except Exception as e:
            logger.error(f"Error updating existing credentials: {e}")
            raise CredentialStorageError("update", existing_cred.user_id, existing_cred.broker_name, str(e))
    
    def _create_new_credentials(self, user_id: int, broker_name: str, credentials: Dict[str, str]) -> UserBrokerCredentials:
        """
        Create new credential record
        
        Args:
            user_id: User ID
            broker_name: Broker name
            credentials: Credential values
            
        Returns:
            UserBrokerCredentials: New credential record
        """
        try:
            # Store additional broker-specific fields as JSON
            additional_config = {}
            for key, value in credentials.items():
                if key not in ['api_key', 'api_secret', 'client_id', 'redirect_url'] and value:
                    additional_config[key] = self.encrypt_credential(value, key)
            
            new_cred = UserBrokerCredentials(
                user_id=user_id,
                broker_name=broker_name,
                api_key_encrypted=self.encrypt_credential(credentials.get('api_key', ''), 'api_key'),
                api_secret_encrypted=self.encrypt_credential(credentials.get('api_secret', ''), 'api_secret'),
                client_id_encrypted=self.encrypt_credential(credentials.get('client_id', ''), 'client_id'),
                redirect_url=credentials.get('redirect_url', ''),
                additional_config=json.dumps(additional_config) if additional_config else None
            )
            
            return new_cred
            
        except CredentialEncryptionError:
            # Re-raise encryption errors
            raise
        except Exception as e:
            logger.error(f"Error creating new credentials: {e}")
            raise CredentialStorageError("create", user_id, broker_name, str(e))
    
    def get_credentials(self, user_id: int, broker_name: str) -> Optional[Dict[str, str]]:
        """
        Retrieve and decrypt broker credentials for a user with comprehensive error handling
        
        Args:
            user_id: User ID
            broker_name: Name of the broker
            
        Returns:
            Dict containing decrypted credentials or None if not found
            
        Raises:
            CredentialNotFoundError: If credentials are not found
            CredentialEncryptionError: If decryption fails
            CredentialStorageError: If database operation fails
        """
        try:
            logger.debug(f"Retrieving credentials for user {user_id} and broker {broker_name}")
            
            cred = db_session.query(UserBrokerCredentials).filter_by(
                user_id=user_id, broker_name=broker_name
            ).first()
            
            if not cred:
                logger.warning(f"No credentials found for user {user_id} and broker {broker_name}")
                raise CredentialNotFoundError(user_id, broker_name)
            
            try:
                # Decrypt standard fields
                credentials = {}
                
                if cred.api_key_encrypted:
                    credentials['api_key'] = self.decrypt_credential(cred.api_key_encrypted, 'api_key')
                
                if cred.api_secret_encrypted:
                    credentials['api_secret'] = self.decrypt_credential(cred.api_secret_encrypted, 'api_secret')
                
                if cred.client_id_encrypted:
                    credentials['client_id'] = self.decrypt_credential(cred.client_id_encrypted, 'client_id')
                
                if cred.redirect_url:
                    credentials['redirect_url'] = cred.redirect_url
                
                # Decrypt additional config fields
                if cred.additional_config:
                    try:
                        additional_config = json.loads(cred.additional_config)
                        for key, encrypted_value in additional_config.items():
                            if encrypted_value:  # Only decrypt non-empty values
                                credentials[key] = self.decrypt_credential(encrypted_value, key)
                    except json.JSONDecodeError as e:
                        logger.error(f"Error parsing additional config for user {user_id}, broker {broker_name}: {e}")
                        # Don't fail completely, just log the error and continue without additional config
                
                # Log successful retrieval with field summary (without sensitive data)
                retrieved_fields = list(credentials.keys())
                logger.info(f"Successfully retrieved and decrypted credentials for user {user_id} and broker {broker_name} with fields: {retrieved_fields}")
                return credentials
                
            except CredentialEncryptionError:
                # Re-raise decryption errors
                raise
            except Exception as e:
                logger.error(f"Error decrypting credentials for user {user_id}, broker {broker_name}: {e}")
                raise CredentialStorageError("retrieve", user_id, broker_name, str(e))
            
        except (CredentialNotFoundError, CredentialEncryptionError, CredentialStorageError):
            # Re-raise our custom exceptions
            raise
        except Exception as e:
            logger.error(f"Unexpected error retrieving credentials for user {user_id}, broker {broker_name}: {e}")
            raise CredentialStorageError("retrieve", user_id, broker_name, str(e))
    
    def update_credentials(self, user_id: int, broker_name: str, credentials: Dict[str, str]) -> bool:
        """
        Update existing broker credentials for a user
        
        Args:
            user_id: User ID
            broker_name: Name of the broker
            credentials: Dictionary of credential key-value pairs
            
        Returns:
            bool: True if successful, False otherwise
        """
        return self.store_credentials(user_id, broker_name, credentials)
    
    def delete_credentials(self, user_id: int, broker_name: str) -> bool:
        """
        Delete broker credentials for a user
        
        Args:
            user_id: User ID
            broker_name: Name of the broker
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            cred = db_session.query(UserBrokerCredentials).filter_by(
                user_id=user_id, broker_name=broker_name
            ).first()
            
            if cred:
                db_session.delete(cred)
                db_session.commit()
                logger.info(f"Successfully deleted credentials for user {user_id} and broker {broker_name}")
                return True
            else:
                logger.warning(f"No credentials found to delete for user {user_id} and broker {broker_name}")
                return False
                
        except Exception as e:
            db_session.rollback()
            logger.error(f"Error deleting credentials: {e}")
            return False
    
    def get_user_broker(self, user_id: int) -> Optional[str]:
        """
        Get the selected broker for a user
        
        Args:
            user_id: User ID
            
        Returns:
            str: Broker name or None if not set
        """
        try:
            user = db_session.query(User).filter_by(id=user_id).first()
            return user.selected_broker if user else None
        except Exception as e:
            logger.error(f"Error getting user broker: {e}")
            return None
    
    def get_user_brokers(self, user_id: int) -> List[str]:
        """
        Get all brokers that have credentials stored for a user
        
        Args:
            user_id: User ID
            
        Returns:
            List of broker names
        """
        try:
            credentials = db_session.query(UserBrokerCredentials).filter_by(user_id=user_id).all()
            return [cred.broker_name for cred in credentials]
        except Exception as e:
            logger.error(f"Error getting user brokers: {e}")
            return []
    
    def get_broker_configuration(self, broker_name: str = None) -> Dict[str, Any]:
        """
        Get broker configuration schema
        
        Args:
            broker_name: Specific broker name or None for all brokers
            
        Returns:
            Dict containing broker configuration
        """
        if broker_name:
            return self.broker_config.get(broker_name, {})
        return self.broker_config
    
    def validate_credentials(self, broker_name: str, credentials: Dict[str, str]) -> tuple[bool, List[str]]:
        """
        Validate broker credentials against the configuration schema with comprehensive validation
        
        Args:
            broker_name: Name of the broker
            credentials: Dictionary of credential key-value pairs
            
        Returns:
            Tuple of (is_valid, list_of_errors)
            
        Raises:
            BrokerNotSupportedError: If broker is not supported
            CredentialValidationError: If validation fails with detailed errors
        """
        try:
            return self._validate_credentials_comprehensive(broker_name, credentials)
        except (BrokerNotSupportedError, CredentialValidationError):
            # Re-raise our custom exceptions
            raise
        except Exception as e:
            logger.error(f"Unexpected error during credential validation: {e}")
            raise CredentialValidationError(broker_name, [f"Validation error: {str(e)}"])
    
    def _validate_credentials_comprehensive(self, broker_name: str, credentials: Dict[str, str]) -> tuple[bool, List[str]]:
        """
        Comprehensive credential validation with detailed error reporting
        
        Args:
            broker_name: Name of the broker
            credentials: Dictionary of credential key-value pairs
            
        Returns:
            Tuple of (is_valid, list_of_errors)
        """
        errors = []
        field_errors = {}
        
        # Check if broker is supported
        if broker_name not in self.broker_config:
            supported_brokers = list(self.broker_config.keys())
            raise BrokerNotSupportedError(broker_name, supported_brokers)
        
        config = self.broker_config[broker_name]
        
        # Check required fields
        missing_fields = []
        for field in config["required_fields"]:
            if field not in credentials or not credentials[field].strip():
                missing_fields.append(field)
                field_errors[field] = "This field is required"
                errors.append(f"Missing required field: {field}")
        
        if missing_fields:
            raise MissingRequiredFieldError(broker_name, missing_fields)
        
        # Validate field formats
        format_errors = self._validate_field_formats(broker_name, credentials, config)
        if format_errors:
            errors.extend(format_errors['errors'])
            field_errors.update(format_errors['field_errors'])
        
        # Check for unknown fields (log warning but don't fail validation)
        all_fields = config["required_fields"] + config["optional_fields"]
        unknown_fields = []
        for field in credentials:
            if field not in all_fields:
                unknown_fields.append(field)
                logger.warning(f"Unknown field '{field}' for broker '{broker_name}'")
        
        # Validate field lengths and content
        length_errors = self._validate_field_lengths(broker_name, credentials, config)
        if length_errors:
            errors.extend(length_errors['errors'])
            field_errors.update(length_errors['field_errors'])
        
        # If we have validation errors, raise detailed exception
        if errors:
            raise CredentialValidationError(broker_name, errors, field_errors)
        
        return True, []
    
    def _validate_field_formats(self, broker_name: str, credentials: Dict[str, str], config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate credential field formats based on broker-specific requirements
        
        Args:
            broker_name: Name of the broker
            credentials: Dictionary of credential key-value pairs
            config: Broker configuration
            
        Returns:
            Dict containing errors and field_errors lists
        """
        errors = []
        field_errors = {}
        
        # Define format validation patterns
        format_patterns = {
            'api_key': {
                'pattern': r'^[a-zA-Z0-9_-]+$',
                'description': 'alphanumeric characters, underscores, and hyphens only',
                'min_length': 8,
                'max_length': 100
            },
            'api_secret': {
                'pattern': r'^[a-zA-Z0-9_-]+$',
                'description': 'alphanumeric characters, underscores, and hyphens only',
                'min_length': 16,
                'max_length': 200
            },
            'client_id': {
                'pattern': r'^[a-zA-Z0-9_-]+$',
                'description': 'alphanumeric characters, underscores, and hyphens only',
                'min_length': 4,
                'max_length': 50
            },
            'redirect_url': {
                'pattern': r'^https?://[^\s/$.?#].[^\s]*$',
                'description': 'valid HTTP or HTTPS URL',
                'min_length': 10,
                'max_length': 500
            },
            'user_id': {
                'pattern': r'^[a-zA-Z0-9_@.-]+$',
                'description': 'alphanumeric characters, underscores, @, dots, and hyphens only',
                'min_length': 3,
                'max_length': 50
            },
            'password': {
                'min_length': 4,
                'max_length': 100,
                'description': 'minimum 4 characters'
            },
            'pan': {
                'pattern': r'^[A-Z]{5}[0-9]{4}[A-Z]{1}$',
                'description': 'valid PAN format (e.g., ABCDE1234F)',
                'min_length': 10,
                'max_length': 10
            },
            'dob': {
                'pattern': r'^\d{4}-\d{2}-\d{2}$|^\d{2}-\d{2}-\d{4}$|^\d{2}/\d{2}/\d{4}$',
                'description': 'valid date format (YYYY-MM-DD, DD-MM-YYYY, or DD/MM/YYYY)',
                'min_length': 8,
                'max_length': 10
            },
            'imei': {
                'pattern': r'^\d{15}$',
                'description': '15-digit IMEI number',
                'min_length': 15,
                'max_length': 15
            }
        }
        
        # Broker-specific format overrides
        broker_specific_formats = {
            'zerodha': {
                'api_key': {'min_length': 32, 'max_length': 32},
                'api_secret': {'min_length': 40, 'max_length': 40}
            },
            'angel': {
                'api_key': {'min_length': 8, 'max_length': 50},
                'client_id': {'pattern': r'^[A-Z0-9]+$', 'description': 'uppercase alphanumeric only'}
            },
            'upstox': {
                'api_key': {'min_length': 20, 'max_length': 50}
            },
            'dhan': {
                'client_id': {'pattern': r'^\d+$', 'description': 'numeric only'},
                'access_token': {'min_length': 20, 'max_length': 200}
            },
            'fyers': {
                'app_id': {'pattern': r'^[A-Z0-9-]+$', 'description': 'uppercase alphanumeric with hyphens'}
            }
        }
        
        # Apply broker-specific overrides
        if broker_name in broker_specific_formats:
            for field, overrides in broker_specific_formats[broker_name].items():
                if field in format_patterns:
                    format_patterns[field].update(overrides)
        
        # Validate each credential field
        for field, value in credentials.items():
            if not value or not value.strip():
                continue  # Skip empty values (required field validation is done separately)
            
            value = value.strip()
            
            # Get format requirements for this field
            format_req = format_patterns.get(field)
            if not format_req:
                continue  # No specific format requirements for this field
            
            # Check length requirements
            if 'min_length' in format_req and len(value) < format_req['min_length']:
                error_msg = f"Field '{field}' must be at least {format_req['min_length']} characters long"
                errors.append(error_msg)
                field_errors[field] = f"Minimum {format_req['min_length']} characters required"
                continue
            
            if 'max_length' in format_req and len(value) > format_req['max_length']:
                error_msg = f"Field '{field}' must be no more than {format_req['max_length']} characters long"
                errors.append(error_msg)
                field_errors[field] = f"Maximum {format_req['max_length']} characters allowed"
                continue
            
            # Check pattern requirements
            if 'pattern' in format_req:
                pattern = format_req['pattern']
                if not re.match(pattern, value):
                    error_msg = f"Field '{field}' has invalid format: {format_req['description']}"
                    errors.append(error_msg)
                    field_errors[field] = f"Invalid format: {format_req['description']}"
        
        return {'errors': errors, 'field_errors': field_errors}
    
    def _validate_field_lengths(self, broker_name: str, credentials: Dict[str, str], config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate credential field lengths for security and database constraints
        
        Args:
            broker_name: Name of the broker
            credentials: Dictionary of credential key-value pairs
            config: Broker configuration
            
        Returns:
            Dict containing errors and field_errors lists
        """
        errors = []
        field_errors = {}
        
        # General length limits for database storage
        general_limits = {
            'api_key': 500,
            'api_secret': 500,
            'client_id': 200,
            'redirect_url': 1000,
            'access_token': 1000,
            'user_id': 100,
            'password': 200,
            'app_name': 100,
            'app_source': 100,
            'user_key': 500,
            'encryption_key': 500,
            'app_key': 500,
            'secret_key': 500,
            'source': 100,
            'consumer_key': 500,
            'consumer_secret': 500,
            'factor2': 100,
            'vc': 100,
            'imei': 20,
            'pan': 15,
            'dob': 15,
            'app_secret': 500,
            'client_secret': 500,
            'app_id': 200
        }
        
        for field, value in credentials.items():
            if not value:
                continue
            
            # Check against general database limits
            max_length = general_limits.get(field, 1000)  # Default max length
            if len(value) > max_length:
                error_msg = f"Field '{field}' exceeds maximum length of {max_length} characters"
                errors.append(error_msg)
                field_errors[field] = f"Maximum {max_length} characters allowed"
            
            # Check for suspicious patterns that might indicate invalid credentials
            if len(value.strip()) == 0:
                error_msg = f"Field '{field}' cannot be empty or contain only whitespace"
                errors.append(error_msg)
                field_errors[field] = "Field cannot be empty"
            
            # Check for potentially dangerous characters
            dangerous_chars = ['<', '>', '"', "'", '&', '\n', '\r', '\t']
            if any(char in value for char in dangerous_chars):
                error_msg = f"Field '{field}' contains invalid characters"
                errors.append(error_msg)
                field_errors[field] = "Contains invalid characters"
        
        return {'errors': errors, 'field_errors': field_errors}
    
    def get_supported_brokers(self) -> List[Dict[str, str]]:
        """
        Get list of all supported brokers with display names
        
        Returns:
            List of dictionaries with broker info
        """
        return [
            {
                "name": broker_name,
                "display_name": config["display_name"]
            }
            for broker_name, config in self.broker_config.items()
        ]

# Global instance
broker_credential_manager = BrokerCredentialManager()