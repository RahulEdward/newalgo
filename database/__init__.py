# Database initialization module for serverless deployment

import os
import logging

logger = logging.getLogger(__name__)

def init_all_databases():
    """Initialize all database tables for serverless deployment"""
    try:
        # Import and initialize user database
        from database.user_db import init_db as init_user_db
        init_user_db()
        logger.info("User database initialized")
    except Exception as e:
        logger.warning(f"Could not initialize user database: {e}")
    
    try:
        # Import and initialize auth database
        from database.auth_db import init_db as init_auth_db
        init_auth_db()
        logger.info("Auth database initialized")
    except Exception as e:
        logger.warning(f"Could not initialize auth database: {e}")
    
    try:
        # Import and initialize settings database
        from database.settings_db import init_db as init_settings_db
        init_settings_db()
        logger.info("Settings database initialized")
    except Exception as e:
        logger.warning(f"Could not initialize settings database: {e}")
    
    try:
        # Import and initialize analyzer database
        from database.analyzer_db import init_db as init_analyzer_db
        init_analyzer_db()
        logger.info("Analyzer database initialized")
    except Exception as e:
        logger.warning(f"Could not initialize analyzer database: {e}")
    
    try:
        # Import and initialize API log database
        from database.apilog_db import init_db as init_apilog_db
        init_apilog_db()
        logger.info("API log database initialized")
    except Exception as e:
        logger.warning(f"Could not initialize API log database: {e}")
    
    try:
        # Import and initialize strategy database
        from database.strategy_db import init_db as init_strategy_db
        init_strategy_db()
        logger.info("Strategy database initialized")
    except Exception as e:
        logger.warning(f"Could not initialize strategy database: {e}")
    
    logger.info("Database initialization completed")