import json
import os
from datetime import datetime
from typing import Dict, List, Optional, Any

class SimpleJSONDatabase:
    """
    Simple JSON-based database for user management and data persistence.
    This is a lightweight solution for the serverless environment.
    """
    
    def __init__(self, db_file: str = "algogenie_db.json"):
        self.db_file = db_file
        self.data = self._load_database()
    
    def _load_database(self) -> Dict[str, Any]:
        """Load database from JSON file or create new one"""
        try:
            if os.path.exists(self.db_file):
                with open(self.db_file, 'r') as f:
                    return json.load(f)
            else:
                # Initialize with default structure
                return {
                    "users": {},
                    "api_keys": {},
                    "orders": [],
                    "portfolios": {},
                    "broker_sessions": {},
                    "metadata": {
                        "created_at": datetime.now().isoformat(),
                        "version": "1.0.01"
                    }
                }
        except Exception as e:
            print(f"Error loading database: {e}")
            return self._get_default_structure()
    
    def _get_default_structure(self) -> Dict[str, Any]:
        """Get default database structure"""
        return {
            "users": {},
            "api_keys": {},
            "orders": [],
            "portfolios": {},
            "broker_sessions": {},
            "metadata": {
                "created_at": datetime.now().isoformat(),
                "version": "1.0.01"
            }
        }
    
    def _save_database(self) -> bool:
        """Save database to JSON file"""
        try:
            with open(self.db_file, 'w') as f:
                json.dump(self.data, f, indent=2, default=str)
            return True
        except Exception as e:
            print(f"Error saving database: {e}")
            return False
    
    # User Management
    def create_user(self, user_id: str, email: str, name: str, broker: str = None) -> Dict[str, Any]:
        """Create a new user"""
        user_data = {
            "user_id": user_id,
            "email": email,
            "name": name,
            "broker": broker,
            "created_at": datetime.now().isoformat(),
            "last_login": None,
            "status": "active"
        }
        
        self.data["users"][user_id] = user_data
        self._save_database()
        return user_data
    
    def get_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Get user by ID"""
        return self.data["users"].get(user_id)
    
    def update_user(self, user_id: str, updates: Dict[str, Any]) -> bool:
        """Update user information"""
        if user_id in self.data["users"]:
            self.data["users"][user_id].update(updates)
            self.data["users"][user_id]["updated_at"] = datetime.now().isoformat()
            self._save_database()
            return True
        return False
    
    # API Key Management
    def create_api_key(self, user_id: str, key: str, permissions: List[str] = None) -> Dict[str, Any]:
        """Create API key for user"""
        if permissions is None:
            permissions = ["read", "write"]
        
        api_key_data = {
            "user_id": user_id,
            "key": key,
            "permissions": permissions,
            "created_at": datetime.now().isoformat(),
            "last_used": None,
            "status": "active"
        }
        
        self.data["api_keys"][key] = api_key_data
        self._save_database()
        return api_key_data
    
    def validate_api_key(self, key: str) -> Optional[Dict[str, Any]]:
        """Validate API key and return user info"""
        api_key_data = self.data["api_keys"].get(key)
        if api_key_data and api_key_data["status"] == "active":
            # Update last used timestamp
            api_key_data["last_used"] = datetime.now().isoformat()
            self._save_database()
            return api_key_data
        return None
    
    def revoke_api_key(self, key: str) -> bool:
        """Revoke API key"""
        if key in self.data["api_keys"]:
            self.data["api_keys"][key]["status"] = "revoked"
            self.data["api_keys"][key]["revoked_at"] = datetime.now().isoformat()
            self._save_database()
            return True
        return False
    
    # Order Management
    def save_order(self, order_data: Dict[str, Any]) -> str:
        """Save order to database"""
        order_id = order_data.get("order_id", f"ORD_{len(self.data['orders']) + 1}")
        order_data["order_id"] = order_id
        order_data["created_at"] = datetime.now().isoformat()
        
        self.data["orders"].append(order_data)
        self._save_database()
        return order_id
    
    def get_orders(self, user_id: str = None, limit: int = 100) -> List[Dict[str, Any]]:
        """Get orders, optionally filtered by user"""
        orders = self.data["orders"]
        
        if user_id:
            orders = [order for order in orders if order.get("user_id") == user_id]
        
        # Return most recent orders first
        return sorted(orders, key=lambda x: x.get("created_at", ""), reverse=True)[:limit]
    
    def update_order_status(self, order_id: str, status: str, updates: Dict[str, Any] = None) -> bool:
        """Update order status"""
        for order in self.data["orders"]:
            if order.get("order_id") == order_id:
                order["status"] = status
                order["updated_at"] = datetime.now().isoformat()
                if updates:
                    order.update(updates)
                self._save_database()
                return True
        return False
    
    # Portfolio Management
    def save_portfolio(self, user_id: str, portfolio_data: Dict[str, Any]) -> bool:
        """Save portfolio data for user"""
        portfolio_data["user_id"] = user_id
        portfolio_data["updated_at"] = datetime.now().isoformat()
        
        self.data["portfolios"][user_id] = portfolio_data
        self._save_database()
        return True
    
    def get_portfolio(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Get portfolio data for user"""
        return self.data["portfolios"].get(user_id)
    
    # Broker Session Management
    def save_broker_session(self, user_id: str, broker: str, session_data: Dict[str, Any]) -> bool:
        """Save broker session data"""
        session_key = f"{user_id}_{broker}"
        session_data["user_id"] = user_id
        session_data["broker"] = broker
        session_data["created_at"] = datetime.now().isoformat()
        
        self.data["broker_sessions"][session_key] = session_data
        self._save_database()
        return True
    
    def get_broker_session(self, user_id: str, broker: str) -> Optional[Dict[str, Any]]:
        """Get broker session data"""
        session_key = f"{user_id}_{broker}"
        return self.data["broker_sessions"].get(session_key)
    
    def delete_broker_session(self, user_id: str, broker: str) -> bool:
        """Delete broker session"""
        session_key = f"{user_id}_{broker}"
        if session_key in self.data["broker_sessions"]:
            del self.data["broker_sessions"][session_key]
            self._save_database()
            return True
        return False
    
    # Utility Methods
    def get_stats(self) -> Dict[str, Any]:
        """Get database statistics"""
        return {
            "total_users": len(self.data["users"]),
            "total_api_keys": len(self.data["api_keys"]),
            "total_orders": len(self.data["orders"]),
            "total_portfolios": len(self.data["portfolios"]),
            "total_broker_sessions": len(self.data["broker_sessions"]),
            "database_size_kb": os.path.getsize(self.db_file) / 1024 if os.path.exists(self.db_file) else 0,
            "last_updated": datetime.now().isoformat()
        }
    
    def cleanup_old_data(self, days: int = 30) -> Dict[str, int]:
        """Clean up old data (orders, sessions older than specified days)"""
        from datetime import timedelta
        
        cutoff_date = datetime.now() - timedelta(days=days)
        cutoff_str = cutoff_date.isoformat()
        
        # Clean old orders
        original_orders = len(self.data["orders"])
        self.data["orders"] = [
            order for order in self.data["orders"]
            if order.get("created_at", "") > cutoff_str
        ]
        orders_cleaned = original_orders - len(self.data["orders"])
        
        # Clean old broker sessions
        original_sessions = len(self.data["broker_sessions"])
        sessions_to_remove = []
        for key, session in self.data["broker_sessions"].items():
            if session.get("created_at", "") < cutoff_str:
                sessions_to_remove.append(key)
        
        for key in sessions_to_remove:
            del self.data["broker_sessions"][key]
        
        sessions_cleaned = len(sessions_to_remove)
        
        if orders_cleaned > 0 or sessions_cleaned > 0:
            self._save_database()
        
        return {
            "orders_cleaned": orders_cleaned,
            "sessions_cleaned": sessions_cleaned,
            "total_cleaned": orders_cleaned + sessions_cleaned
        }

# Global database instance
db = SimpleJSONDatabase()

# Convenience functions for easy import
def get_database():
    """Get the global database instance"""
    return db

def validate_api_key(key: str) -> Optional[Dict[str, Any]]:
    """Validate API key - convenience function"""
    return db.validate_api_key(key)

def get_user_by_api_key(key: str) -> Optional[Dict[str, Any]]:
    """Get user information by API key"""
    api_key_data = db.validate_api_key(key)
    if api_key_data:
        return db.get_user(api_key_data["user_id"])
    return None