# utils/config.py

from dotenv import load_dotenv
import os

# Load environment variables from .env file with override=True to ensure values are updated
load_dotenv(override=True)

def get_broker_api_key():
    """
    DEPRECATED: This function is deprecated and should not be used.
    Broker credentials are now stored in the database and injected per user session.
    Use the credential injection service instead.
    """
    return None

def get_broker_api_secret():
    """
    DEPRECATED: This function is deprecated and should not be used.
    Broker credentials are now stored in the database and injected per user session.
    Use the credential injection service instead.
    """
    return None

def get_login_rate_limit_min():
    return os.getenv("LOGIN_RATE_LIMIT_MIN", "5 per minute")

def get_login_rate_limit_hour():
    return os.getenv("LOGIN_RATE_LIMIT_HOUR", "25 per hour")

def get_host_server():
    return os.getenv('HOST_SERVER', 'http://127.0.0.1:5000')
