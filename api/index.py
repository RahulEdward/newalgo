import json
import os
import time
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from datetime import datetime

# Import database functionality
try:
    from .database import get_database, validate_api_key, get_user_by_api_key
    db = get_database()
except ImportError:
    # Fallback for when database module is not available
    db = None
    def validate_api_key(key): return {"user_id": "demo_user"} if len(key) >= 10 else None
    def get_user_by_api_key(key): return {"user_id": "demo_user", "name": "Demo User"} if len(key) >= 10 else None

# Import logging functionality
try:
    from .logger import get_logger
    logger = get_logger()
except ImportError:
    # Fallback logger
    class DummyLogger:
        def log_request(self, *args, **kwargs): pass
        def log_response(self, *args, **kwargs): pass
        def log_error(self, *args, **kwargs): pass
        def log_authentication(self, *args, **kwargs): pass
        def get_logs(self, *args, **kwargs): return []
        def get_error_summary(self, *args, **kwargs): return {}
        def get_performance_metrics(self, *args, **kwargs): return {}
    logger = DummyLogger()

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        """Handle GET requests with comprehensive logging"""
        start_time = time.time()
        parsed_path = urlparse(self.path)
        path = parsed_path.path
        
        # Log incoming request
        user_id = None
        try:
            api_key = self.headers.get('X-API-Key') or self.headers.get('Authorization', '').replace('Bearer ', '')
            if api_key:
                api_key_data = validate_api_key(api_key)
                if api_key_data:
                    user_data = get_user_by_api_key(api_key)
                    user_id = user_data.get('user_id') if user_data else None
        except:
            pass
        
        logger.log_request('GET', path, dict(self.headers), user_id, self.client_address[0])
        
        try:
            self._handle_get_request(path, parsed_path)
            # Log successful response
            response_time = time.time() - start_time
            logger.log_response(path, 200, response_time, user_id)
        except Exception as e:
            # Log error
            response_time = time.time() - start_time
            logger.log_error('GET_REQUEST_ERROR', str(e), path, user_id)
            logger.log_response(path, 500, response_time, user_id)
            self.send_json_response({
                "error": "Internal Server Error",
                "message": "An unexpected error occurred"
            }, status_code=500)
    
    def _handle_get_request(self, path, parsed_path):
        """Handle GET requests"""
        query_params = parse_qs(parsed_path.query)
        
        # Authentication check for specific protected endpoints only
        protected_endpoints = [
            '/api/broker/orders', '/api/broker/portfolio', '/api/portfolio/holdings', 
            '/api/portfolio/summary', '/api/logs', '/api/monitoring/errors', 
            '/api/monitoring/performance'
        ]
        
        if path in protected_endpoints:
            if not self.authenticate_request():
                return
        
        if path == '/' or path == '/api':
            self.send_json_response({
                "status": "AlgoGenie API is running",
                "version": "1.0.01",
                "message": "Enhanced broker API deployment successful",
                "features": ["Broker Authentication", "Order Management", "Portfolio Data", "Market Information"]
            })
        elif path == '/api/health':
            self.send_json_response({
                "status": "healthy",
                "timestamp": datetime.now().isoformat(),
                "uptime": "Available"
            })
        elif path == '/api/status':
            self.send_json_response({
                "api_status": "active",
                "version": "1.0.01",
                "endpoints": {
                    "public": ["/", "/api/health", "/api/status", "/api/docs"],
                    "broker": ["/api/broker/auth", "/api/broker/orders", "/api/broker/positions"],
                    "portfolio": ["/api/portfolio/holdings", "/api/portfolio/summary"],
                    "market": ["/api/market/quote", "/api/market/search"]
                }
            })
        elif path == '/api/docs':
            self.send_json_response({
                "title": "AlgoGenie API Documentation",
                "version": "1.0.01",
                "description": "Comprehensive trading and broker management API",
                "endpoints": {
                    "GET /": "API status and information",
                    "GET /api/health": "Health check endpoint",
                    "GET /api/status": "Detailed API status",
                    "POST /api/broker/auth": "Authenticate with broker",
                    "GET /api/broker/orders": "Get order history",
                    "POST /api/broker/orders": "Place new order",
                    "GET /api/broker/positions": "Get current positions",
                    "GET /api/portfolio/holdings": "Get portfolio holdings",
                    "GET /api/portfolio/summary": "Get portfolio summary",
                    "GET /api/market/quote": "Get market quote for symbol",
                    "GET /api/market/search": "Search for trading symbols"
                },
                "authentication": "API Key required for broker and portfolio endpoints"
            })
        elif path == '/api/broker/orders':
            # Get orders for authenticated user
            user_id = getattr(self, 'current_user', {}).get('user_id', 'demo_user')
            
            # Get orders from database if available
            if db:
                orders = db.get_orders(user_id=user_id, limit=50)
                if not orders:
                    # Return sample data if no orders found
                    orders = [{
                        "order_id": "ORD001",
                        "symbol": "RELIANCE",
                        "exchange": "NSE",
                        "quantity": 10,
                        "price": 2500.00,
                        "order_type": "LIMIT",
                        "side": "BUY",
                        "status": "COMPLETE",
                        "timestamp": datetime.now().isoformat(),
                        "user_id": user_id
                    }]
            else:
                # Fallback sample data
                orders = [{
                    "order_id": "ORD001",
                    "symbol": "RELIANCE",
                    "exchange": "NSE",
                    "quantity": 10,
                    "price": 2500.00,
                    "order_type": "LIMIT",
                    "side": "BUY",
                    "status": "COMPLETE",
                    "timestamp": datetime.now().isoformat()
                }]
            
            self.send_json_response({
                "status": "success",
                "data": {
                    "orders": orders,
                    "total_orders": len(orders)
                }
            })
        elif path == '/api/broker/positions':
            self.send_json_response({
                "status": "success",
                "data": {
                    "positions": [
                        {
                            "symbol": "RELIANCE",
                            "exchange": "NSE",
                            "quantity": 10,
                            "average_price": 2500.00,
                            "current_price": 2520.00,
                            "pnl": 200.00,
                            "pnl_percentage": 0.8
                        }
                    ],
                    "total_pnl": 200.00
                }
            })
        elif path == '/api/broker/portfolio':
            # Get portfolio for authenticated user
            user_id = getattr(self, 'current_user', {}).get('user_id', 'demo_user')
            
            # Get portfolio from database if available
            if db:
                portfolio = db.get_portfolio(user_id=user_id)
                if not portfolio:
                    # Return sample data if no portfolio found
                    portfolio = [{
                        "symbol": "RELIANCE",
                        "exchange": "NSE",
                        "quantity": 10,
                        "average_price": 2450.00,
                        "current_price": 2500.00,
                        "pnl": 500.00,
                        "pnl_percent": 2.04,
                        "user_id": user_id
                    }]
            else:
                # Fallback sample data
                portfolio = [{
                    "symbol": "RELIANCE",
                    "exchange": "NSE",
                    "quantity": 10,
                    "average_price": 2450.00,
                    "current_price": 2500.00,
                    "pnl": 500.00,
                    "pnl_percent": 2.04
                }]
            
            self.send_json_response({
                "status": "success",
                "data": {
                    "holdings": portfolio,
                    "total_value": sum(holding.get('current_price', 0) * holding.get('quantity', 0) for holding in portfolio),
                    "total_pnl": sum(holding.get('pnl', 0) for holding in portfolio)
                }
            })
        elif path == '/api/portfolio/holdings':
            self.send_json_response({
                "status": "success",
                "data": {
                    "holdings": [
                        {
                            "symbol": "RELIANCE",
                            "exchange": "NSE",
                            "quantity": 100,
                            "average_price": 2400.00,
                            "current_price": 2520.00,
                            "investment_value": 240000.00,
                            "current_value": 252000.00,
                            "pnl": 12000.00,
                            "pnl_percentage": 5.0
                        }
                    ],
                    "total_investment": 240000.00,
                    "total_current_value": 252000.00,
                    "total_pnl": 12000.00
                }
            })
        elif path == '/api/portfolio/summary':
            self.send_json_response({
                "status": "success",
                "data": {
                    "total_investment": 240000.00,
                    "current_value": 252000.00,
                    "total_pnl": 12000.00,
                    "pnl_percentage": 5.0,
                    "day_pnl": 1500.00,
                    "holdings_count": 1
                }
            })
        elif path == '/api/market/quote':
            symbol = query_params.get('symbol', [''])[0]
            if not symbol:
                self.send_json_response({
                    "error": "Missing symbol parameter"
                }, status_code=400)
                return
            
            self.send_json_response({
                "status": "success",
                "data": {
                    "symbol": symbol,
                    "exchange": "NSE",
                    "ltp": 2520.00,
                    "open": 2500.00,
                    "high": 2530.00,
                    "low": 2495.00,
                    "close": 2510.00,
                    "volume": 1000000,
                    "timestamp": datetime.now().isoformat()
                }
            })
        elif path == '/api/market/search':
            query = query_params.get('q', [''])[0]
            if not query:
                self.send_json_response({
                    "error": "Missing search query parameter 'q'"
                }, status_code=400)
                return
            
            self.send_json_response({
                "status": "success",
                "data": {
                    "results": [
                        {
                            "symbol": "RELIANCE",
                            "name": "Reliance Industries Limited",
                            "exchange": "NSE",
                            "instrument_type": "EQ"
                        },
                        {
                            "symbol": "RELIANCEPP",
                            "name": "Reliance Industries PP",
                            "exchange": "NSE",
                            "instrument_type": "EQ"
                        }
                    ],
                    "query": query,
                    "total_results": 2
                }
            })
        elif path == '/api/logs':
            # API logs endpoint for monitoring
            if not self.authenticate_request():
                return
            
            log_type = query_params.get('type', [None])[0]
            limit = int(query_params.get('limit', [100])[0])
            
            logs = logger.get_logs(log_type, limit)
            
            self.send_json_response({
                "status": "success",
                "data": {
                    "logs": logs,
                    "total_logs": len(logs),
                    "log_type": log_type or "all"
                }
            })
        
        elif path == '/api/monitoring/errors':
            # Error monitoring endpoint
            if not self.authenticate_request():
                return
            
            hours = int(query_params.get('hours', [24])[0])
            error_summary = logger.get_error_summary(hours)
            
            self.send_json_response({
                "status": "success",
                "data": error_summary
            })
        
        elif path == '/api/monitoring/performance':
            # Performance monitoring endpoint
            if not self.authenticate_request():
                return
            
            hours = int(query_params.get('hours', [24])[0])
            performance_metrics = logger.get_performance_metrics(hours)
            
            self.send_json_response({
                "status": "success",
                "data": performance_metrics
            })
        
        elif path == '/api/docs' or path == '/docs':
            # API Documentation endpoint with interactive Swagger/OpenAPI interface
            swagger_html = """
<!DOCTYPE html>
<html>
<head>
    <title>AlgoGenie API Documentation</title>
    <link rel="stylesheet" type="text/css" href="https://unpkg.com/swagger-ui-dist@3.25.0/swagger-ui.css" />
    <style>
        html { box-sizing: border-box; overflow: -moz-scrollbars-vertical; overflow-y: scroll; }
        *, *:before, *:after { box-sizing: inherit; }
        body { margin:0; background: #fafafa; }
    </style>
</head>
<body>
    <div id="swagger-ui"></div>
    <script src="https://unpkg.com/swagger-ui-dist@3.25.0/swagger-ui-bundle.js"></script>
    <script src="https://unpkg.com/swagger-ui-dist@3.25.0/swagger-ui-standalone-preset.js"></script>
    <script>
        window.onload = function() {
            const ui = SwaggerUIBundle({
                url: '/api/openapi.json',
                dom_id: '#swagger-ui',
                deepLinking: true,
                presets: [
                    SwaggerUIBundle.presets.apis,
                    SwaggerUIStandalonePreset
                ],
                plugins: [
                    SwaggerUIBundle.plugins.DownloadUrl
                ],
                layout: "StandaloneLayout"
            });
        };
    </script>
</body>
</html>
            """
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(swagger_html.encode())
            return
        
        elif path == '/api/openapi.json':
            # OpenAPI specification
            openapi_spec = {
                "openapi": "3.0.0",
                "info": {
                    "title": "AlgoGenie API",
                    "version": "1.0.01",
                    "description": "Comprehensive trading and broker management API for AlgoGenie platform",
                    "contact": {
                        "name": "AlgoGenie Support",
                        "email": "support@algogenie.com"
                    }
                },
                "servers": [
                    {
                        "url": "https://algogenie1-0-01-main-kx6dzalvs-projects.vercel.app",
                        "description": "Production server"
                    }
                ],
                "security": [
                    {
                        "ApiKeyAuth": []
                    }
                ],
                "components": {
                    "securitySchemes": {
                        "ApiKeyAuth": {
                            "type": "apiKey",
                            "in": "header",
                            "name": "X-API-Key"
                        }
                    }
                },
                "paths": {
                    "/": {
                        "get": {
                            "summary": "API Status",
                            "description": "Get API status and version information",
                            "responses": {
                                "200": {
                                    "description": "API status information",
                                    "content": {
                                        "application/json": {
                                            "schema": {
                                                "type": "object",
                                                "properties": {
                                                    "status": {"type": "string"},
                                                    "version": {"type": "string"},
                                                    "message": {"type": "string"}
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    },
                    "/api/broker/authenticate": {
                        "post": {
                            "summary": "Authenticate with broker",
                            "description": "Authenticate with a specific broker using credentials",
                            "security": [{"ApiKeyAuth": []}],
                            "requestBody": {
                                "required": True,
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "properties": {
                                                "broker": {"type": "string", "example": "zerodha"},
                                                "credentials": {
                                                    "type": "object",
                                                    "properties": {
                                                        "user_id": {"type": "string"},
                                                        "password": {"type": "string"},
                                                        "totp": {"type": "string"}
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            },
                            "responses": {
                                "200": {
                                    "description": "Authentication successful",
                                    "content": {
                                        "application/json": {
                                            "schema": {
                                                "type": "object",
                                                "properties": {
                                                    "status": {"type": "string"},
                                                    "message": {"type": "string"},
                                                    "session_token": {"type": "string"}
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    },
                    "/api/broker/orders": {
                        "get": {
                            "summary": "Get user orders",
                            "description": "Retrieve all orders for the authenticated user",
                            "security": [{"ApiKeyAuth": []}],
                            "responses": {
                                "200": {
                                    "description": "List of user orders",
                                    "content": {
                                        "application/json": {
                                            "schema": {
                                                "type": "object",
                                                "properties": {
                                                    "status": {"type": "string"},
                                                    "data": {
                                                        "type": "object",
                                                        "properties": {
                                                            "orders": {
                                                                "type": "array",
                                                                "items": {
                                                                    "type": "object",
                                                                    "properties": {
                                                                        "order_id": {"type": "string"},
                                                                        "symbol": {"type": "string"},
                                                                        "exchange": {"type": "string"},
                                                                        "quantity": {"type": "number"},
                                                                        "price": {"type": "number"},
                                                                        "order_type": {"type": "string"},
                                                                        "side": {"type": "string"},
                                                                        "status": {"type": "string"},
                                                                        "timestamp": {"type": "string"}
                                                                    }
                                                                }
                                                            },
                                                            "total_orders": {"type": "number"}
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        },
                        "post": {
                            "summary": "Place new order",
                            "description": "Place a new trading order",
                            "security": [{"ApiKeyAuth": []}],
                            "requestBody": {
                                "required": True,
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "properties": {
                                                "symbol": {"type": "string", "example": "RELIANCE"},
                                                "exchange": {"type": "string", "example": "NSE"},
                                                "quantity": {"type": "number", "example": 10},
                                                "price": {"type": "number", "example": 2500.00},
                                                "order_type": {"type": "string", "example": "LIMIT"},
                                                "side": {"type": "string", "example": "BUY"}
                                            }
                                        }
                                    }
                                }
                            },
                            "responses": {
                                "200": {
                                    "description": "Order placed successfully",
                                    "content": {
                                        "application/json": {
                                            "schema": {
                                                "type": "object",
                                                "properties": {
                                                    "status": {"type": "string"},
                                                    "message": {"type": "string"},
                                                    "order_id": {"type": "string"}
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    },
                    "/api/broker/portfolio": {
                        "get": {
                            "summary": "Get user portfolio",
                            "description": "Retrieve portfolio holdings for the authenticated user",
                            "security": [{"ApiKeyAuth": []}],
                            "responses": {
                                "200": {
                                    "description": "User portfolio data",
                                    "content": {
                                        "application/json": {
                                            "schema": {
                                                "type": "object",
                                                "properties": {
                                                    "status": {"type": "string"},
                                                    "data": {
                                                        "type": "object",
                                                        "properties": {
                                                            "holdings": {
                                                                "type": "array",
                                                                "items": {
                                                                    "type": "object",
                                                                    "properties": {
                                                                        "symbol": {"type": "string"},
                                                                        "exchange": {"type": "string"},
                                                                        "quantity": {"type": "number"},
                                                                        "average_price": {"type": "number"},
                                                                        "current_price": {"type": "number"},
                                                                        "pnl": {"type": "number"},
                                                                        "pnl_percent": {"type": "number"}
                                                                    }
                                                                }
                                                            },
                                                            "total_value": {"type": "number"},
                                                            "total_pnl": {"type": "number"}
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            self.send_json_response(openapi_spec)
            return
    
        else:
            self.send_json_response({
                "error": "Endpoint not found",
                "message": f"The endpoint '{path}' was not found. Visit /api/docs for API documentation.",
                "available_endpoints": {
                    "public": ["/", "/api", "/api/health", "/api/status", "/api/docs"],
                    "broker": ["/api/broker/auth", "/api/broker/orders", "/api/broker/positions", "/api/broker/portfolio"],
                    "portfolio": ["/api/portfolio/holdings", "/api/portfolio/summary"],
                    "market": ["/api/market/quote", "/api/market/search"],
                    "monitoring": ["/api/logs", "/api/monitoring/errors", "/api/monitoring/performance"]
                }
            }, status_code=404)
    
    def do_POST(self):
        parsed_path = urlparse(self.path)
        path = parsed_path.path
        
        # Read request body
        content_length = int(self.headers.get('Content-Length', 0))
        post_data = self.rfile.read(content_length).decode('utf-8') if content_length > 0 else '{}'
        
        try:
            request_data = json.loads(post_data)
        except json.JSONDecodeError:
            request_data = {}
        
        # Authentication check for protected endpoints
        if path.startswith('/api/broker/') and path != '/api/broker/auth':
            if not self.authenticate_request():
                return
        
        if path == '/api/echo':
            self.send_json_response({
                "message": "Echo endpoint",
                "received_data": request_data,
                "timestamp": datetime.now().isoformat()
            })
        elif path == '/api/broker/auth':
            broker = request_data.get('broker', '')
            api_key = request_data.get('api_key', '')
            api_secret = request_data.get('api_secret', '')
            
            if not all([broker, api_key, api_secret]):
                self.send_json_response({
                    "error": "Missing required fields",
                    "required": ["broker", "api_key", "api_secret"]
                }, status_code=400)
                return
            
            # Simulate broker authentication
            self.send_json_response({
                "status": "success",
                "message": f"Successfully authenticated with {broker}",
                "access_token": f"token_{int(time.time())}",
                "expires_in": 3600,
                "broker": broker
            })
        elif path == '/api/broker/orders':
            # Place new order
            symbol = request_data.get('symbol', '')
            quantity = request_data.get('quantity', 0)
            price = request_data.get('price', 0)
            order_type = request_data.get('order_type', 'MARKET')
            side = request_data.get('side', 'BUY')
            
            if not all([symbol, quantity]):
                self.send_json_response({
                    "error": "Missing required fields",
                    "required": ["symbol", "quantity"]
                }, status_code=400)
                return
            
            order_id = f"ORD{int(time.time())}"
            self.send_json_response({
                "status": "success",
                "message": "Order placed successfully",
                "data": {
                    "order_id": order_id,
                    "symbol": symbol,
                    "quantity": quantity,
                    "price": price,
                    "order_type": order_type,
                    "side": side,
                    "status": "PENDING",
                    "timestamp": datetime.now().isoformat()
                }
            })
        else:
            self.send_json_response({
                "error": "Not Found",
                "message": f"POST endpoint {path} not found"
            }, status_code=404)
    
    def do_OPTIONS(self):
        """Handle OPTIONS requests for CORS"""
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization, X-API-Key')
        self.end_headers()
    
    def authenticate_request(self):
        """Enhanced API key authentication with database validation"""
        api_key = self.headers.get('X-API-Key') or self.headers.get('Authorization', '').replace('Bearer ', '')
        
        if not api_key:
            self.send_json_response({
                "error": "Unauthorized",
                "message": "API key required. Include X-API-Key header or Authorization: Bearer <token>"
            }, status_code=401)
            return False
        
        # Validate API key using database
        api_key_data = validate_api_key(api_key)
        if not api_key_data:
            self.send_json_response({
                "error": "Invalid API key",
                "message": "API key is invalid or has been revoked"
            }, status_code=401)
            return False
        
        # Store user info for use in request handling
        self.current_user = get_user_by_api_key(api_key)
        self.api_key_data = api_key_data
        
        return True
    
    def send_json_response(self, data, status_code=200):
        """Send JSON response with CORS headers"""
        self.send_response(status_code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization, X-API-Key')
        self.end_headers()
        
        response_json = json.dumps(data, indent=2)
        self.wfile.write(response_json.encode('utf-8'))