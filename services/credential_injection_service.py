# services/credential_injection_service.py

import os
import threading
import time
import weakref
from typing import Dict, Optional, Any, Set
from contextlib import contextmanager
from flask import session, g
from services.broker_credential_service import broker_credential_manager
from services.credential_exceptions import (
    CredentialInjectionError, SessionIsolationError, CredentialNotFoundError
)
from utils.logging import get_logger

logger = get_logger(__name__)

class CredentialInjector:
    """
    Service for temporarily injecting user-specific broker credentials into environment variables.
    Provides thread-safe, session-based credential injection for broker authentication with
    automatic cleanup mechanisms for multiple concurrent users.
    
    Note: Due to environment variables being process-global, true isolation requires
    careful coordination and immediate cleanup after use.
    """
    
    def __init__(self):
        self._thread_local = threading.local()
        self._session_credentials: Dict[str, Dict[str, str]] = {}
        self._session_lock = threading.RLock()
        self._active_sessions: Set[str] = set()
        self._cleanup_registry = weakref.WeakSet()
        # Global environment lock to prevent concurrent environment modifications
        self._env_lock = threading.RLock()
        
    def inject_credentials_for_user(self, user_id: int, broker_name: str, session_id: Optional[str] = None) -> bool:
        """
        Inject user's broker credentials into environment variables temporarily with session isolation
        
        Args:
            user_id: User ID
            broker_name: Name of the broker
            session_id: Optional session ID for session-based isolation
            
        Returns:
            bool: True if successful, False otherwise
            
        Raises:
            CredentialNotFoundError: If credentials are not found
            CredentialInjectionError: If injection fails
            SessionIsolationError: If session isolation is violated
        """
        try:
            # Get session ID from Flask session if not provided
            if session_id is None:
                session_id = self._get_session_id()
            
            logger.info(f"Attempting to inject credentials for user {user_id}, broker {broker_name}, session {session_id}")
            
            # Ensure session isolation - check if another user's credentials are active
            with self._session_lock:
                if session_id in self._session_credentials:
                    existing_session = self._session_credentials[session_id]
                    if existing_session['user_id'] != user_id:
                        logger.warning(f"Session isolation violation detected: session {session_id} has credentials for user {existing_session['user_id']}, expected user {user_id}")
                        # Force clear the conflicting session
                        self._force_clear_session_credentials(session_id)
            
            # Get user credentials from database
            try:
                credentials = broker_credential_manager.get_credentials(user_id, broker_name)
            except CredentialNotFoundError:
                logger.error(f"No credentials found for user {user_id} and broker {broker_name}")
                raise CredentialInjectionError(user_id, broker_name, session_id, "Credentials not found in database")
            except Exception as e:
                logger.error(f"Error retrieving credentials for user {user_id} and broker {broker_name}: {e}")
                raise CredentialInjectionError(user_id, broker_name, session_id, f"Failed to retrieve credentials: {str(e)}")
            
            if not credentials:
                raise CredentialInjectionError(user_id, broker_name, session_id, "Retrieved credentials are empty")
            
            # Map credentials to environment variable names
            try:
                env_mapping = self._get_env_mapping(broker_name, credentials)
                if not env_mapping:
                    raise CredentialInjectionError(user_id, broker_name, session_id, "No environment variables mapped from credentials")
            except Exception as e:
                logger.error(f"Error mapping credentials to environment variables: {e}")
                raise CredentialInjectionError(user_id, broker_name, session_id, f"Failed to map credentials: {str(e)}")
            
            # Thread-safe credential injection with enhanced session isolation
            try:
                with self._session_lock:
                    # Initialize thread-local storage if needed
                    if not hasattr(self._thread_local, 'original_values'):
                        self._thread_local.original_values = {}
                    elif self._thread_local.original_values:
                        # If thread-local already has values, ensure they're for the same session
                        if hasattr(self._thread_local, 'session_id') and self._thread_local.session_id != session_id:
                            logger.warning(f"Thread-local storage has credentials for different session, clearing")
                            self._clear_thread_local_credentials()
                    
                    # Set thread-local session metadata
                    self._thread_local.session_id = session_id
                    self._thread_local.user_id = user_id
                    self._thread_local.broker_name = broker_name
                    self._thread_local.injection_time = time.time()
                    
                    # Store session-based credentials for tracking
                    self._session_credentials[session_id] = {
                        'user_id': user_id,
                        'broker_name': broker_name,
                        'env_mapping': env_mapping.copy(),
                        'injection_time': time.time(),
                        'thread_id': threading.current_thread().ident
                    }
                    self._active_sessions.add(session_id)
                    
                    # Set environment variables with global lock for true isolation
                    with self._env_lock:
                        for env_var, value in env_mapping.items():
                            # Backup original value only if not already backed up
                            if env_var not in self._thread_local.original_values:
                                self._thread_local.original_values[env_var] = os.environ.get(env_var)
                            # Set new value
                            os.environ[env_var] = value
                            logger.debug(f"Set {env_var} for user {user_id} in session {session_id} (thread {threading.current_thread().ident})")
                
                logger.info(f"Successfully injected credentials for user {user_id} and broker {broker_name} in session {session_id}")
                return True
                
            except Exception as e:
                logger.error(f"Error during credential injection process: {e}")
                # Attempt to clean up any partial injection
                try:
                    self.clear_temporary_credentials(session_id)
                except Exception as cleanup_error:
                    logger.error(f"Error during cleanup after failed injection: {cleanup_error}")
                raise CredentialInjectionError(user_id, broker_name, session_id, f"Injection process failed: {str(e)}")
            
        except (CredentialNotFoundError, CredentialInjectionError, SessionIsolationError):
            # Re-raise our custom exceptions
            raise
        except Exception as e:
            logger.error(f"Unexpected error injecting credentials for user {user_id}, broker {broker_name}, session {session_id}: {e}")
            raise CredentialInjectionError(user_id, broker_name, session_id, f"Unexpected error: {str(e)}")
    
    def clear_temporary_credentials(self, session_id: Optional[str] = None) -> None:
        """Clear temporarily injected credentials and restore original values with session isolation"""
        try:
            # Get session ID from Flask session if not provided
            if session_id is None:
                session_id = self._get_session_id()
            
            with self._session_lock:
                # Verify session ownership before clearing
                if session_id in self._session_credentials:
                    session_data = self._session_credentials[session_id]
                    current_thread_id = threading.current_thread().ident
                    
                    # Only clear if this is the same thread that injected the credentials
                    # or if we're explicitly clearing a specific session
                    if (hasattr(self._thread_local, 'session_id') and 
                        self._thread_local.session_id == session_id) or \
                       session_data.get('thread_id') == current_thread_id:
                        
                        # Clear thread-local credentials
                        self._clear_thread_local_credentials()
                        
                        # Clear session-based credentials
                        del self._session_credentials[session_id]
                        
                        # Remove from active sessions
                        self._active_sessions.discard(session_id)
                        
                        logger.info(f"Successfully cleared temporary credentials for session {session_id} (thread {current_thread_id})")
                    else:
                        logger.warning(f"Cannot clear credentials for session {session_id} - not owned by current thread {current_thread_id}")
                else:
                    # Session not found in tracking, but still clear thread-local if it matches
                    if (hasattr(self._thread_local, 'session_id') and 
                        self._thread_local.session_id == session_id):
                        self._clear_thread_local_credentials()
                        logger.info(f"Cleared thread-local credentials for session {session_id}")
                    else:
                        logger.debug(f"No credentials found to clear for session {session_id}")
                
        except Exception as e:
            logger.error(f"Error clearing temporary credentials for session {session_id}: {e}")
    
    def _clear_thread_local_credentials(self) -> None:
        """Clear thread-local credential storage with global environment lock"""
        if hasattr(self._thread_local, 'original_values'):
            with self._env_lock:
                for env_var, original_value in self._thread_local.original_values.items():
                    if original_value is None:
                        # Remove the environment variable if it didn't exist before
                        os.environ.pop(env_var, None)
                        logger.debug(f"Removed {env_var} from environment")
                    else:
                        # Restore original value
                        os.environ[env_var] = original_value
                        logger.debug(f"Restored {env_var} to original value")
            
            # Clear the backup
            self._thread_local.original_values = {}
        
        # Clear thread-local session info
        for attr in ['session_id', 'user_id', 'broker_name', 'injection_time']:
            if hasattr(self._thread_local, attr):
                delattr(self._thread_local, attr)
    
    def _force_clear_session_credentials(self, session_id: str) -> None:
        """Force clear session credentials without thread ownership checks"""
        if session_id in self._session_credentials:
            session_data = self._session_credentials[session_id]
            env_mapping = session_data.get('env_mapping', {})
            
            # Clear environment variables for this session with global lock
            with self._env_lock:
                for env_var in env_mapping.keys():
                    os.environ.pop(env_var, None)
                    logger.debug(f"Force removed {env_var} for session {session_id}")
            
            # Remove from tracking
            del self._session_credentials[session_id]
            self._active_sessions.discard(session_id)
            
            logger.info(f"Force cleared credentials for session {session_id}")
    
    def _get_env_mapping(self, broker_name: str, credentials: Dict[str, str]) -> Dict[str, str]:
        """
        Map broker credentials to environment variable names
        
        Args:
            broker_name: Name of the broker
            credentials: Dictionary of credential key-value pairs
            
        Returns:
            Dict mapping environment variable names to values
        """
        # Standard mapping for most brokers
        env_mapping = {}
        
        # Common mappings
        if 'api_key' in credentials:
            env_mapping['BROKER_API_KEY'] = credentials['api_key']
        if 'api_secret' in credentials:
            env_mapping['BROKER_API_SECRET'] = credentials['api_secret']
        if 'client_id' in credentials:
            env_mapping['BROKER_CLIENT_ID'] = credentials['client_id']
        if 'redirect_url' in credentials:
            env_mapping['BROKER_REDIRECT_URL'] = credentials['redirect_url']
        
        # Broker-specific mappings
        broker_specific_mappings = {
            'dhan': {
                'client_id': 'BROKER_API_KEY',  # Dhan uses client_id as API key
                'access_token': 'BROKER_API_SECRET'  # Dhan uses access_token as secret
            },
            'fyers': {
                'app_id': 'BROKER_API_KEY',
                'secret_key': 'BROKER_API_SECRET'
            },
            'aliceblue': {
                'user_id': 'BROKER_USER_ID',
                'api_key': 'BROKER_API_KEY'
            },
            'fivepaisa': {
                'app_name': 'BROKER_APP_NAME',
                'app_source': 'BROKER_APP_SOURCE',
                'user_id': 'BROKER_USER_ID',
                'password': 'BROKER_PASSWORD',
                'user_key': 'BROKER_USER_KEY',
                'encryption_key': 'BROKER_ENCRYPTION_KEY'
            },
            'fivepaisaxts': {
                'app_key': 'BROKER_API_KEY',
                'secret_key': 'BROKER_API_SECRET',
                'source': 'BROKER_SOURCE'
            },
            'kotak': {
                'consumer_key': 'BROKER_API_KEY',
                'access_token': 'BROKER_ACCESS_TOKEN',
                'consumer_secret': 'BROKER_API_SECRET'
            },
            'shoonya': {
                'user_id': 'BROKER_USER_ID',
                'password': 'BROKER_PASSWORD',
                'factor2': 'BROKER_FACTOR2',
                'vc': 'BROKER_VC',
                'app_key': 'BROKER_API_KEY',
                'imei': 'BROKER_IMEI'
            },
            'firstock': {
                'user_id': 'BROKER_USER_ID',
                'password': 'BROKER_PASSWORD',
                'pan': 'BROKER_PAN',
                'dob': 'BROKER_DOB'
            },
            'zebu': {
                'user_id': 'BROKER_USER_ID',
                'password': 'BROKER_PASSWORD',
                'api_key': 'BROKER_API_KEY'
            },
            'tradejini': {
                'user_id': 'BROKER_USER_ID',
                'password': 'BROKER_PASSWORD',
                'api_key': 'BROKER_API_KEY'
            },
            'iifl': {
                'app_key': 'BROKER_API_KEY',
                'app_secret': 'BROKER_API_SECRET'
            },
            'ibulls': {
                'app_key': 'BROKER_API_KEY',
                'app_secret': 'BROKER_API_SECRET'
            },
            'indmoney': {
                'client_id': 'BROKER_API_KEY',
                'client_secret': 'BROKER_API_SECRET'
            },
            'wisdom': {
                'api_key': 'BROKER_API_KEY',
                'api_secret': 'BROKER_API_SECRET',
                'client_id': 'BROKER_CLIENT_ID'
            },
            'pocketful': {
                'client_id': 'BROKER_API_KEY',
                'client_secret': 'BROKER_API_SECRET'
            }
        }
        
        # Apply broker-specific mappings
        if broker_name in broker_specific_mappings:
            specific_mapping = broker_specific_mappings[broker_name]
            for cred_key, env_var in specific_mapping.items():
                if cred_key in credentials:
                    env_mapping[env_var] = credentials[cred_key]
        
        return env_mapping
    
    def _get_session_id(self) -> str:
        """Get session ID from Flask session or generate a thread-based ID"""
        try:
            # Try to get Flask session ID
            if hasattr(session, 'sid') and session.sid:
                return session.sid
            elif 'user' in session:
                # Fallback to user-based session ID
                return f"user_{session['user']}_{threading.current_thread().ident}"
            else:
                # Fallback to thread-based ID
                return f"thread_{threading.current_thread().ident}"
        except RuntimeError:
            # Outside Flask context, use thread-based ID
            return f"thread_{threading.current_thread().ident}"
    
    def _register_for_cleanup(self, session_id: str) -> None:
        """Register session for automatic cleanup (currently disabled)"""
        # Automatic cleanup disabled to prevent immediate garbage collection
        # Use explicit cleanup via clear_temporary_credentials() or context manager
        pass
    
    def cleanup_expired_sessions(self, max_age_seconds: int = 3600) -> int:
        """
        Clean up expired credential sessions
        
        Args:
            max_age_seconds: Maximum age of sessions before cleanup (default: 1 hour)
            
        Returns:
            Number of sessions cleaned up
        """
        cleaned_count = 0
        current_time = time.time()
        
        with self._session_lock:
            expired_sessions = []
            
            for session_id, session_data in self._session_credentials.items():
                if current_time - session_data['injection_time'] > max_age_seconds:
                    expired_sessions.append(session_id)
            
            for session_id in expired_sessions:
                try:
                    # Don't call clear_temporary_credentials as it might affect current thread
                    # Just remove from tracking
                    del self._session_credentials[session_id]
                    self._active_sessions.discard(session_id)
                    cleaned_count += 1
                    logger.info(f"Cleaned up expired session: {session_id}")
                except Exception as e:
                    logger.error(f"Error cleaning up session {session_id}: {e}")
        
        if cleaned_count > 0:
            logger.info(f"Cleaned up {cleaned_count} expired credential sessions")
        
        return cleaned_count
    
    def get_active_sessions(self) -> Dict[str, Dict[str, Any]]:
        """
        Get information about currently active credential sessions
        
        Returns:
            Dictionary of active sessions with their metadata
        """
        with self._session_lock:
            return {
                session_id: {
                    'user_id': data['user_id'],
                    'broker_name': data['broker_name'],
                    'injection_time': data['injection_time'],
                    'age_seconds': time.time() - data['injection_time']
                }
                for session_id, data in self._session_credentials.items()
            }
    
    @contextmanager
    def credential_context(self, user_id: int, broker_name: str, session_id: Optional[str] = None):
        """
        Context manager for temporary credential injection with session isolation
        
        Args:
            user_id: User ID
            broker_name: Name of the broker
            session_id: Optional session ID for isolation
            
        Usage:
            with injector.credential_context(user_id, broker_name):
                # Credentials are available in environment
                result = broker_auth_function()
            # Credentials are automatically cleaned up
        """
        success = self.inject_credentials_for_user(user_id, broker_name, session_id)
        if not success:
            raise RuntimeError(f"Failed to inject credentials for user {user_id} and broker {broker_name}")
        
        try:
            yield
        finally:
            self.clear_temporary_credentials(session_id)
    
    def get_injected_credentials(self, session_id: Optional[str] = None) -> Dict[str, str]:
        """
        Get currently injected credentials (for debugging purposes)
        
        Args:
            session_id: Optional session ID to get credentials for
            
        Returns:
            Dict of currently injected environment variables
        """
        if session_id is None:
            session_id = self._get_session_id()
        
        with self._session_lock:
            if session_id in self._session_credentials:
                env_mapping = self._session_credentials[session_id]['env_mapping']
                # For concurrent access, return the stored mapping rather than current env vars
                # since environment variables might have been overwritten by other threads
                return env_mapping.copy()
            
            # Fallback to thread-local if available
            if hasattr(self._thread_local, 'original_values'):
                return {
                    env_var: os.environ.get(env_var, '')
                    for env_var in self._thread_local.original_values.keys()
                }
        
        return {}
    
    def get_session_credentials(self, session_id: Optional[str] = None) -> Dict[str, str]:
        """
        Get credentials for a specific session without relying on environment variables
        
        Args:
            session_id: Optional session ID to get credentials for
            
        Returns:
            Dict of credentials for the session
        """
        if session_id is None:
            session_id = self._get_session_id()
        
        with self._session_lock:
            if session_id in self._session_credentials:
                return self._session_credentials[session_id]['env_mapping'].copy()
        
        return {}
    
    def is_session_active(self, session_id: Optional[str] = None) -> bool:
        """
        Check if a session has active credential injection
        
        Args:
            session_id: Optional session ID to check
            
        Returns:
            True if session has active credentials, False otherwise
        """
        if session_id is None:
            session_id = self._get_session_id()
        
        with self._session_lock:
            return session_id in self._active_sessions
    
    def force_cleanup_session(self, session_id: str) -> bool:
        """
        Force cleanup of a specific session's credentials
        
        Args:
            session_id: Session ID to cleanup
            
        Returns:
            True if cleanup was successful, False otherwise
        """
        try:
            with self._session_lock:
                if session_id in self._session_credentials:
                    # Get the environment variables that were set for this session
                    env_mapping = self._session_credentials[session_id]['env_mapping']
                    
                    # Only clear if this is the current thread's session
                    current_session = self._get_session_id()
                    if session_id == current_session and hasattr(self._thread_local, 'original_values'):
                        self.clear_temporary_credentials(session_id)
                    else:
                        # Force clear for other sessions
                        self._force_clear_session_credentials(session_id)
                    
                    logger.info(f"Force cleaned up session: {session_id}")
                    return True
                else:
                    logger.warning(f"Session {session_id} not found for cleanup")
                    return False
        except Exception as e:
            logger.error(f"Error force cleaning session {session_id}: {e}")
            return False
    
    def ensure_session_isolation(self, user_id: int, session_id: Optional[str] = None) -> bool:
        """
        Ensure that the current session is properly isolated from other users' sessions
        
        Args:
            user_id: Expected user ID for this session
            session_id: Optional session ID to check
            
        Returns:
            True if session is properly isolated, False otherwise
            
        Raises:
            SessionIsolationError: If session isolation is violated and cannot be resolved
        """
        try:
            if session_id is None:
                session_id = self._get_session_id()
            
            logger.debug(f"Ensuring session isolation for user {user_id}, session {session_id}")
            
            with self._session_lock:
                isolation_violations = []
                
                # Check if session exists and belongs to the correct user
                if session_id in self._session_credentials:
                    session_data = self._session_credentials[session_id]
                    if session_data['user_id'] != user_id:
                        violation_msg = f"Session {session_id} belongs to user {session_data['user_id']}, expected user {user_id}"
                        isolation_violations.append(violation_msg)
                        logger.warning(f"Session isolation violation: {violation_msg}")
                        
                        # Attempt to force clear the conflicting session
                        try:
                            self._force_clear_session_credentials(session_id)
                            logger.info(f"Successfully cleared conflicting session {session_id}")
                        except Exception as clear_error:
                            logger.error(f"Failed to clear conflicting session {session_id}: {clear_error}")
                            raise SessionIsolationError(user_id, session_data['user_id'], session_id)
                
                # Check thread-local storage for conflicts
                if hasattr(self._thread_local, 'user_id') and self._thread_local.user_id != user_id:
                    # Check if the thread-local session matches the current session
                    if hasattr(self._thread_local, 'session_id') and self._thread_local.session_id != session_id:
                        violation_msg = f"Thread-local has credentials for user {self._thread_local.user_id} (session {self._thread_local.session_id}), expected user {user_id} (session {session_id})"
                        isolation_violations.append(violation_msg)
                        logger.warning(f"Thread-local isolation violation: {violation_msg}")
                        
                        # Attempt to clear thread-local credentials
                        try:
                            self._clear_thread_local_credentials()
                            logger.info(f"Successfully cleared conflicting thread-local credentials")
                        except Exception as clear_error:
                            logger.error(f"Failed to clear thread-local credentials: {clear_error}")
                            raise SessionIsolationError(user_id, self._thread_local.user_id, session_id)
                
                # Check for environment variable conflicts
                current_thread_id = threading.current_thread().ident
                for other_session_id, other_session_data in self._session_credentials.items():
                    if (other_session_id != session_id and 
                        other_session_data['user_id'] != user_id and
                        other_session_data.get('thread_id') == current_thread_id):
                        
                        violation_msg = f"Thread {current_thread_id} has active credentials for user {other_session_data['user_id']} in session {other_session_id}"
                        isolation_violations.append(violation_msg)
                        logger.warning(f"Thread isolation violation: {violation_msg}")
                        
                        # Force clear the conflicting session
                        try:
                            self._force_clear_session_credentials(other_session_id)
                            logger.info(f"Successfully cleared conflicting session {other_session_id} from thread {current_thread_id}")
                        except Exception as clear_error:
                            logger.error(f"Failed to clear conflicting session {other_session_id}: {clear_error}")
                
                if isolation_violations:
                    logger.warning(f"Resolved {len(isolation_violations)} session isolation violations for user {user_id}")
                else:
                    logger.debug(f"Session isolation verified for user {user_id}, session {session_id}")
                
                return True
                
        except SessionIsolationError:
            # Re-raise session isolation errors
            raise
        except Exception as e:
            logger.error(f"Unexpected error ensuring session isolation for user {user_id}, session {session_id}: {e}")
            # Don't raise an exception here, just return False to indicate isolation couldn't be ensured
            return False
    
    def get_session_user(self, session_id: Optional[str] = None) -> Optional[int]:
        """
        Get the user ID associated with a session
        
        Args:
            session_id: Optional session ID to check
            
        Returns:
            User ID if session exists, None otherwise
        """
        if session_id is None:
            session_id = self._get_session_id()
        
        with self._session_lock:
            if session_id in self._session_credentials:
                return self._session_credentials[session_id]['user_id']
            
            # Check thread-local storage as fallback
            if (hasattr(self._thread_local, 'session_id') and 
                self._thread_local.session_id == session_id and
                hasattr(self._thread_local, 'user_id')):
                return self._thread_local.user_id
        
        return None
    
    def cleanup_all_user_sessions(self, user_id: int) -> int:
        """
        Clean up all sessions for a specific user (useful for logout)
        
        Args:
            user_id: User ID to clean up sessions for
            
        Returns:
            Number of sessions cleaned up
        """
        cleaned_count = 0
        
        with self._session_lock:
            sessions_to_clean = []
            
            # Find all sessions for this user
            for session_id, session_data in self._session_credentials.items():
                if session_data['user_id'] == user_id:
                    sessions_to_clean.append(session_id)
            
            # Clean up each session
            for session_id in sessions_to_clean:
                try:
                    self._force_clear_session_credentials(session_id)
                    cleaned_count += 1
                    logger.info(f"Cleaned up session {session_id} for user {user_id}")
                except Exception as e:
                    logger.error(f"Error cleaning up session {session_id} for user {user_id}: {e}")
        
        if cleaned_count > 0:
            logger.info(f"Cleaned up {cleaned_count} sessions for user {user_id}")
        
        return cleaned_count


class _CredentialCleanup:
    """Helper class for automatic credential cleanup using weak references"""
    
    def __init__(self, injector: CredentialInjector, session_id: str):
        self.injector_ref = weakref.ref(injector)
        self.session_id = session_id
    
    def __del__(self):
        """Automatic cleanup when object is garbage collected"""
        try:
            injector = self.injector_ref()
            if injector:
                injector.force_cleanup_session(self.session_id)
        except Exception:
            # Ignore errors during cleanup as we're in garbage collection
            pass


# Global instance
credential_injector = CredentialInjector()