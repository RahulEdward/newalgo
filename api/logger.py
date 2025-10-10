import json
import os
import time
from datetime import datetime
from typing import Dict, Any, Optional

class APILogger:
    """Comprehensive error logging and monitoring system for AlgoGenie API"""
    
    def __init__(self, log_file: str = "api_logs.json"):
        self.log_file = log_file
        self.logs = []
        self.load_logs()
    
    def load_logs(self):
        """Load existing logs from file"""
        try:
            if os.path.exists(self.log_file):
                with open(self.log_file, 'r') as f:
                    self.logs = json.load(f)
        except Exception as e:
            print(f"Error loading logs: {e}")
            self.logs = []
    
    def save_logs(self):
        """Save logs to file"""
        try:
            # Keep only last 1000 logs to prevent file from growing too large
            if len(self.logs) > 1000:
                self.logs = self.logs[-1000:]
            
            with open(self.log_file, 'w') as f:
                json.dump(self.logs, f, indent=2, default=str)
        except Exception as e:
            print(f"Error saving logs: {e}")
    
    def log_request(self, method: str, path: str, headers: Dict[str, str], 
                   user_id: Optional[str] = None, ip_address: Optional[str] = None):
        """Log incoming API request"""
        log_entry = {
            "type": "request",
            "timestamp": datetime.now().isoformat(),
            "method": method,
            "path": path,
            "user_id": user_id,
            "ip_address": ip_address,
            "user_agent": headers.get('User-Agent', 'Unknown'),
            "content_type": headers.get('Content-Type', 'Unknown')
        }
        self.logs.append(log_entry)
        self.save_logs()
    
    def log_response(self, path: str, status_code: int, response_time: float,
                    user_id: Optional[str] = None):
        """Log API response"""
        log_entry = {
            "type": "response",
            "timestamp": datetime.now().isoformat(),
            "path": path,
            "status_code": status_code,
            "response_time_ms": round(response_time * 1000, 2),
            "user_id": user_id
        }
        self.logs.append(log_entry)
        self.save_logs()
    
    def log_error(self, error_type: str, message: str, path: str, 
                 user_id: Optional[str] = None, stack_trace: Optional[str] = None):
        """Log error occurrence"""
        log_entry = {
            "type": "error",
            "timestamp": datetime.now().isoformat(),
            "error_type": error_type,
            "message": message,
            "path": path,
            "user_id": user_id,
            "stack_trace": stack_trace
        }
        self.logs.append(log_entry)
        self.save_logs()
    
    def log_authentication(self, success: bool, user_id: Optional[str] = None,
                          ip_address: Optional[str] = None, reason: Optional[str] = None):
        """Log authentication attempts"""
        log_entry = {
            "type": "authentication",
            "timestamp": datetime.now().isoformat(),
            "success": success,
            "user_id": user_id,
            "ip_address": ip_address,
            "reason": reason
        }
        self.logs.append(log_entry)
        self.save_logs()
    
    def log_database_operation(self, operation: str, table: str, success: bool,
                              user_id: Optional[str] = None, error: Optional[str] = None):
        """Log database operations"""
        log_entry = {
            "type": "database",
            "timestamp": datetime.now().isoformat(),
            "operation": operation,
            "table": table,
            "success": success,
            "user_id": user_id,
            "error": error
        }
        self.logs.append(log_entry)
        self.save_logs()
    
    def get_logs(self, log_type: Optional[str] = None, limit: int = 100) -> list:
        """Retrieve logs with optional filtering"""
        filtered_logs = self.logs
        
        if log_type:
            filtered_logs = [log for log in self.logs if log.get('type') == log_type]
        
        # Return most recent logs first
        return list(reversed(filtered_logs))[-limit:]
    
    def get_error_summary(self, hours: int = 24) -> Dict[str, Any]:
        """Get error summary for the last N hours"""
        cutoff_time = datetime.now().timestamp() - (hours * 3600)
        
        recent_errors = [
            log for log in self.logs 
            if log.get('type') == 'error' and 
            datetime.fromisoformat(log['timestamp']).timestamp() > cutoff_time
        ]
        
        error_counts = {}
        for error in recent_errors:
            error_type = error.get('error_type', 'Unknown')
            error_counts[error_type] = error_counts.get(error_type, 0) + 1
        
        return {
            "total_errors": len(recent_errors),
            "error_types": error_counts,
            "time_period_hours": hours,
            "recent_errors": recent_errors[-10:]  # Last 10 errors
        }
    
    def get_performance_metrics(self, hours: int = 24) -> Dict[str, Any]:
        """Get performance metrics for the last N hours"""
        cutoff_time = datetime.now().timestamp() - (hours * 3600)
        
        recent_responses = [
            log for log in self.logs 
            if log.get('type') == 'response' and 
            datetime.fromisoformat(log['timestamp']).timestamp() > cutoff_time
        ]
        
        if not recent_responses:
            return {"message": "No response data available"}
        
        response_times = [log.get('response_time_ms', 0) for log in recent_responses]
        status_codes = {}
        
        for response in recent_responses:
            status = response.get('status_code', 'Unknown')
            status_codes[status] = status_codes.get(status, 0) + 1
        
        return {
            "total_requests": len(recent_responses),
            "average_response_time_ms": round(sum(response_times) / len(response_times), 2),
            "min_response_time_ms": min(response_times),
            "max_response_time_ms": max(response_times),
            "status_code_distribution": status_codes,
            "time_period_hours": hours
        }

# Global logger instance
logger = APILogger()

def get_logger():
    """Get the global logger instance"""
    return logger