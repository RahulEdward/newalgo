# services/credential_exceptions.py

"""
Custom exception classes for broker credential management.
Provides specific error types for different credential-related failures.
"""

class CredentialError(Exception):
    """Base exception class for all credential-related errors"""
    
    def __init__(self, message: str, error_code: str = None, details: dict = None):
        super().__init__(message)
        self.message = message
        self.error_code = error_code or 'CREDENTIAL_ERROR'
        self.details = details or {}
    
    def to_dict(self):
        """Convert exception to dictionary for JSON responses"""
        return {
            'error': self.error_code,
            'message': self.message,
            'details': self.details
        }


class BrokerNotSupportedError(CredentialError):
    """Raised when an unsupported broker is specified"""
    
    def __init__(self, broker_name: str, supported_brokers: list = None):
        message = f"Broker '{broker_name}' is not supported"
        details = {'broker_name': broker_name}
        if supported_brokers:
            details['supported_brokers'] = supported_brokers
            message += f". Supported brokers: {', '.join(supported_brokers)}"
        super().__init__(message, 'BROKER_NOT_SUPPORTED', details)


class CredentialValidationError(CredentialError):
    """Raised when credential validation fails"""
    
    def __init__(self, broker_name: str, validation_errors: list, field_errors: dict = None):
        message = f"Credential validation failed for broker '{broker_name}'"
        if validation_errors:
            message += f": {'; '.join(validation_errors)}"
        
        details = {
            'broker_name': broker_name,
            'validation_errors': validation_errors,
            'field_errors': field_errors or {}
        }
        super().__init__(message, 'CREDENTIAL_VALIDATION_ERROR', details)


class MissingRequiredFieldError(CredentialValidationError):
    """Raised when required credential fields are missing"""
    
    def __init__(self, broker_name: str, missing_fields: list):
        validation_errors = [f"Missing required field: {field}" for field in missing_fields]
        field_errors = {field: "This field is required" for field in missing_fields}
        super().__init__(broker_name, validation_errors, field_errors)
        self.error_code = 'MISSING_REQUIRED_FIELDS'


class InvalidCredentialFormatError(CredentialValidationError):
    """Raised when credential format is invalid"""
    
    def __init__(self, broker_name: str, field_name: str, expected_format: str, actual_value: str = None):
        validation_errors = [f"Invalid format for field '{field_name}': expected {expected_format}"]
        field_errors = {field_name: f"Expected format: {expected_format}"}
        
        # Call parent constructor first
        super().__init__(broker_name, validation_errors, field_errors)
        
        # Then update details with additional information
        self.details.update({
            'field_name': field_name,
            'expected_format': expected_format
        })
        
        if actual_value:
            self.details['actual_value'] = actual_value[:10] + '...' if len(actual_value) > 10 else actual_value
        
        self.error_code = 'INVALID_CREDENTIAL_FORMAT'


class CredentialEncryptionError(CredentialError):
    """Raised when credential encryption/decryption fails"""
    
    def __init__(self, operation: str, field_name: str = None, original_error: str = None):
        message = f"Credential {operation} failed"
        if field_name:
            message += f" for field '{field_name}'"
        
        details = {'operation': operation}
        if field_name:
            details['field_name'] = field_name
        if original_error:
            details['original_error'] = str(original_error)
            message += f": {original_error}"
        
        super().__init__(message, 'CREDENTIAL_ENCRYPTION_ERROR', details)


class CredentialStorageError(CredentialError):
    """Raised when credential storage operations fail"""
    
    def __init__(self, operation: str, user_id: int, broker_name: str, original_error: str = None):
        message = f"Failed to {operation} credentials for user {user_id} and broker '{broker_name}'"
        
        details = {
            'operation': operation,
            'user_id': user_id,
            'broker_name': broker_name
        }
        
        if original_error:
            details['original_error'] = str(original_error)
            message += f": {original_error}"
        
        super().__init__(message, 'CREDENTIAL_STORAGE_ERROR', details)


class CredentialNotFoundError(CredentialError):
    """Raised when requested credentials are not found"""
    
    def __init__(self, user_id: int, broker_name: str = None):
        if broker_name:
            message = f"No credentials found for user {user_id} and broker '{broker_name}'"
        else:
            message = f"No credentials found for user {user_id}"
        
        details = {'user_id': user_id}
        if broker_name:
            details['broker_name'] = broker_name
        
        super().__init__(message, 'CREDENTIAL_NOT_FOUND', details)


class CredentialInjectionError(CredentialError):
    """Raised when credential injection fails"""
    
    def __init__(self, user_id: int, broker_name: str, session_id: str = None, original_error: str = None):
        message = f"Failed to inject credentials for user {user_id} and broker '{broker_name}'"
        
        details = {
            'user_id': user_id,
            'broker_name': broker_name
        }
        
        if session_id:
            details['session_id'] = session_id
            message += f" in session '{session_id}'"
        
        if original_error:
            details['original_error'] = str(original_error)
            message += f": {original_error}"
        
        super().__init__(message, 'CREDENTIAL_INJECTION_ERROR', details)


class SessionIsolationError(CredentialError):
    """Raised when session isolation is violated"""
    
    def __init__(self, expected_user_id: int, actual_user_id: int, session_id: str):
        message = f"Session isolation violation: session '{session_id}' belongs to user {actual_user_id}, expected user {expected_user_id}"
        
        details = {
            'expected_user_id': expected_user_id,
            'actual_user_id': actual_user_id,
            'session_id': session_id
        }
        
        super().__init__(message, 'SESSION_ISOLATION_ERROR', details)


class BrokerCredentialConfigError(CredentialError):
    """Raised when broker configuration is invalid or missing"""
    
    def __init__(self, broker_name: str, config_issue: str):
        message = f"Broker configuration error for '{broker_name}': {config_issue}"
        
        details = {
            'broker_name': broker_name,
            'config_issue': config_issue
        }
        
        super().__init__(message, 'BROKER_CONFIG_ERROR', details)


class CredentialPermissionError(CredentialError):
    """Raised when user doesn't have permission to access/modify credentials"""
    
    def __init__(self, user_id: int, operation: str, resource: str = None):
        message = f"User {user_id} does not have permission to {operation}"
        if resource:
            message += f" {resource}"
        
        details = {
            'user_id': user_id,
            'operation': operation
        }
        if resource:
            details['resource'] = resource
        
        super().__init__(message, 'CREDENTIAL_PERMISSION_ERROR', details)