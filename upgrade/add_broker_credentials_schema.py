import sys
import os
from dotenv import load_dotenv
from sqlalchemy import text

# Add parent directory to path so we can import from the project
parent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.append(parent_dir)

# Load environment variables from .env file
dotenv_path = os.path.join(parent_dir, '.env')
load_dotenv(dotenv_path)

from sqlalchemy import Column, Text, inspect, String, DateTime, Boolean, Integer, ForeignKey
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import logging
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Define Base
Base = declarative_base()

class UserBrokerCredentials(Base):
    """Class for the user_broker_credentials table"""
    __tablename__ = 'user_broker_credentials'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False)  # Foreign key to users table
    broker_name = Column(String(50), nullable=False)
    api_key_encrypted = Column(Text, nullable=False)
    api_secret_encrypted = Column(Text)
    client_id_encrypted = Column(Text)
    redirect_url = Column(Text)
    additional_config = Column(Text)  # JSON for broker-specific fields
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

def add_broker_credentials_schema():
    """
    Script to add user_broker_credentials table and selected_broker column to users table.
    """
    # Get the database URL from environment
    database_url = os.getenv('DATABASE_URL')
    if not database_url:
        logger.error("DATABASE_URL environment variable not set")
        return False

    # If the database is SQLite, ensure we use the absolute path
    if database_url.startswith('sqlite:///'):
        # Extract the relative path part after sqlite:///
        db_path = database_url.replace('sqlite:///', '')
        # Convert to absolute path if not already
        if not os.path.isabs(db_path):
            abs_db_path = os.path.abspath(os.path.join(parent_dir, db_path))
            database_url = f'sqlite:///{abs_db_path}'
    
    logger.info(f"Using database: {database_url}")
    
    # Ensure the directory exists for SQLite
    if database_url.startswith('sqlite:///'):
        db_path = database_url.replace('sqlite:///', '')
        db_dir = os.path.dirname(db_path)
        if not os.path.exists(db_dir):
            logger.error(f"Database directory does not exist: {db_dir}")
            return False
    
    engine = create_engine(database_url)
    
    try:
        # Connect to the database
        conn = engine.connect()
        inspector = inspect(engine)
        
        # 1. Check if user_broker_credentials table exists, if not create it
        if 'user_broker_credentials' not in inspector.get_table_names():
            logger.info("Creating user_broker_credentials table...")
            
            # Create the table using raw SQL for better control
            create_table_sql = """
            CREATE TABLE user_broker_credentials (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                broker_name VARCHAR(50) NOT NULL,
                api_key_encrypted TEXT NOT NULL,
                api_secret_encrypted TEXT,
                client_id_encrypted TEXT,
                redirect_url TEXT,
                additional_config TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id),
                UNIQUE (user_id, broker_name)
            )
            """
            conn.execute(text(create_table_sql))
            logger.info("user_broker_credentials table created successfully.")
        else:
            logger.info("user_broker_credentials table already exists.")
        
        # 2. Check if selected_broker column exists in users table, if not add it
        users_columns = [col['name'] for col in inspector.get_columns('users')]
        
        if 'selected_broker' not in users_columns:
            logger.info("Adding selected_broker column to users table...")
            conn.execute(text('ALTER TABLE users ADD COLUMN selected_broker VARCHAR(50)'))
            logger.info("selected_broker column added successfully.")
        else:
            logger.info("selected_broker column already exists in users table.")
        
        # 3. Create indexes for performance optimization
        logger.info("Creating indexes for performance optimization...")
        
        # Index on user_id for fast lookups
        try:
            conn.execute(text('CREATE INDEX IF NOT EXISTS idx_user_broker_credentials_user_id ON user_broker_credentials (user_id)'))
            logger.info("Index on user_id created.")
        except Exception as e:
            logger.warning(f"Index on user_id might already exist: {e}")
        
        # Index on broker_name for broker-specific queries
        try:
            conn.execute(text('CREATE INDEX IF NOT EXISTS idx_user_broker_credentials_broker_name ON user_broker_credentials (broker_name)'))
            logger.info("Index on broker_name created.")
        except Exception as e:
            logger.warning(f"Index on broker_name might already exist: {e}")
        
        # Composite index on user_id and broker_name for unique constraint performance
        try:
            conn.execute(text('CREATE INDEX IF NOT EXISTS idx_user_broker_credentials_user_broker ON user_broker_credentials (user_id, broker_name)'))
            logger.info("Composite index on user_id and broker_name created.")
        except Exception as e:
            logger.warning(f"Composite index might already exist: {e}")
        
        # Index on selected_broker in users table
        try:
            conn.execute(text('CREATE INDEX IF NOT EXISTS idx_users_selected_broker ON users (selected_broker)'))
            logger.info("Index on selected_broker in users table created.")
        except Exception as e:
            logger.warning(f"Index on selected_broker might already exist: {e}")
        
        conn.commit()
        conn.close()
        return True
    
    except Exception as e:
        logger.error(f"Error adding broker credentials schema: {e}")
        logger.error(f"Database URL being used: {database_url}")
        return False

if __name__ == "__main__":
    success = add_broker_credentials_schema()
    if success:
        logger.info("Migration completed successfully!")
    else:
        logger.error("Migration failed!")
        sys.exit(1)