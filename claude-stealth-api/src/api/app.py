"""
Main Flask API Application for Claude Stealth API System
"""

import asyncio
from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
from functools import wraps
import os
from datetime import datetime

# Import stealth components
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from stealth.fingerprint_engine import StealthFingerprintEngine, BrowserType, StealthLevel
from proxy.proxy_manager import IntelligentProxyManager, ProxyNode, ProxyType
from rate_limiter.intelligent_limiter import IntelligentRateLimiter
from session.session_manager import SessionManager


app = Flask(__name__,
           template_folder='../../templates',
           static_folder='../../static')
CORS(app)

# Initialize components
fingerprint_engine = StealthFingerprintEngine()
proxy_manager = IntelligentProxyManager()
rate_limiter = IntelligentRateLimiter()
session_manager = SessionManager(fingerprint_engine, proxy_manager, rate_limiter)

# API Key for authentication (in production, use proper secret management)
API_KEYS = {
    'sk_test_demo123': {'name': 'Demo Key', 'tier': 'basic'},
    'sk_live_prod456': {'name': 'Production Key', 'tier': 'premium'}
}


def require_api_key(f):
    """Decorator to require API key authentication"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        api_key = request.headers.get('X-API-Key')

        if not api_key:
            return jsonify({
                'error': {
                    'code': 'MISSING_API_KEY',
                    'message': 'API key is required'
                }
            }), 401

        if api_key not in API_KEYS:
            return jsonify({
                'error': {
                    'code': 'INVALID_API_KEY',
                    'message': 'Invalid API key'
                }
            }), 401

        return f(*args, **kwargs)

    return decorated_function


@app.route('/')
def index():
    """Main dashboard page"""
    return render_template('dashboard.html')


@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'version': '2.0.0'
    })


@app.route('/api/stealth/session', methods=['POST'])
@require_api_key
def create_stealth_session():
    """Create a new stealth session"""
    try:
        data = request.json

        # Validate required fields
        if 'target_domain' not in data:
            return jsonify({
                'error': {
                    'code': 'MISSING_REQUIRED_FIELD',
                    'message': 'target_domain is required'
                }
            }), 400

        target_domain = data['target_domain']

        # Parse stealth level
        stealth_level_str = data.get('stealth_level', 'AGGRESSIVE')
        try:
            stealth_level = StealthLevel[stealth_level_str]
        except KeyError:
            return jsonify({
                'error': {
                    'code': 'INVALID_STEALTH_LEVEL',
                    'message': f'Invalid stealth level: {stealth_level_str}'
                }
            }), 400

        # Parse browser type
        browser_type = None
        if 'browser_profile' in data:
            try:
                browser_type = BrowserType[data['browser_profile'].upper()]
            except KeyError:
                pass

        # Parse proxy requirements
        proxy_requirements = {}
        if 'proxy_preferences' in data:
            prefs = data['proxy_preferences']
            if 'type' in prefs:
                proxy_requirements['provider'] = prefs['type']
            if 'country' in prefs:
                proxy_requirements['country'] = prefs['country']

        # Create session
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        session_id = loop.run_until_complete(
            session_manager.create_session(
                target_domain=target_domain,
                stealth_level=stealth_level,
                browser_type=browser_type,
                proxy_requirements=proxy_requirements if proxy_requirements else None
            )
        )

        # Get session details
        session = loop.run_until_complete(session_manager.get_session(session_id))

        response = {
            'session_id': session_id,
            'expires_at': session.expires_at.isoformat(),
            'fingerprint': {
                'user_agent': session.browser_profile.user_agent,
                'browser_type': session.browser_profile.browser_type.value,
                'platform': session.browser_profile.platform
            }
        }

        if session.proxy:
            response['assigned_proxy'] = {
                'ip': session.proxy.host,
                'country': session.proxy.country,
                'provider': session.proxy.provider.value
            }

        return jsonify(response), 201

    except Exception as e:
        return jsonify({
            'error': {
                'code': 'INTERNAL_ERROR',
                'message': str(e)
            }
        }), 500


@app.route('/api/stealth/request', methods=['POST'])
@require_api_key
def execute_stealth_request():
    """Execute a stealth HTTP request"""
    try:
        data = request.json

        # Validate required fields
        if 'session_id' not in data or 'url' not in data:
            return jsonify({
                'error': {
                    'code': 'MISSING_REQUIRED_FIELDS',
                    'message': 'session_id and url are required'
                }
            }), 400

        session_id = data['session_id']
        url = data['url']
        method = data.get('method', 'GET')
        headers = data.get('headers', {})
        body = data.get('body')
        follow_redirects = data.get('follow_redirects', True)

        # Execute request
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        result = loop.run_until_complete(
            session_manager.make_request(
                session_id=session_id,
                url=url,
                method=method,
                headers=headers,
                body=body,
                follow_redirects=follow_redirects
            )
        )

        if result['success']:
            return jsonify(result), 200
        else:
            status_code = 400
            if 'retry_after' in result:
                status_code = 429
            return jsonify(result), status_code

    except Exception as e:
        return jsonify({
            'error': {
                'code': 'INTERNAL_ERROR',
                'message': str(e)
            }
        }), 500


@app.route('/api/stealth/session/<session_id>', methods=['DELETE'])
@require_api_key
def destroy_stealth_session(session_id):
    """Destroy a stealth session"""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        success = loop.run_until_complete(session_manager.destroy_session(session_id))

        if success:
            return jsonify({'message': 'Session destroyed successfully'}), 200
        else:
            return jsonify({
                'error': {
                    'code': 'SESSION_NOT_FOUND',
                    'message': 'Session not found'
                }
            }), 404

    except Exception as e:
        return jsonify({
            'error': {
                'code': 'INTERNAL_ERROR',
                'message': str(e)
            }
        }), 500


@app.route('/api/stealth/session/<session_id>/rotate-proxy', methods=['POST'])
@require_api_key
def rotate_session_proxy(session_id):
    """Rotate proxy for a session"""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        success = loop.run_until_complete(session_manager.rotate_proxy(session_id))

        if success:
            return jsonify({'message': 'Proxy rotated successfully'}), 200
        else:
            return jsonify({
                'error': {
                    'code': 'ROTATION_FAILED',
                    'message': 'Failed to rotate proxy'
                }
            }), 400

    except Exception as e:
        return jsonify({
            'error': {
                'code': 'INTERNAL_ERROR',
                'message': str(e)
            }
        }), 500


@app.route('/api/stats/sessions', methods=['GET'])
@require_api_key
def get_session_statistics():
    """Get session statistics"""
    try:
        stats = session_manager.get_session_statistics()
        return jsonify(stats), 200
    except Exception as e:
        return jsonify({
            'error': {
                'code': 'INTERNAL_ERROR',
                'message': str(e)
            }
        }), 500


@app.route('/api/stats/proxies', methods=['GET'])
@require_api_key
def get_proxy_statistics():
    """Get proxy pool statistics"""
    try:
        stats = proxy_manager.get_pool_statistics()
        return jsonify(stats), 200
    except Exception as e:
        return jsonify({
            'error': {
                'code': 'INTERNAL_ERROR',
                'message': str(e)
            }
        }), 500


@app.route('/api/stats/rate-limiter', methods=['GET'])
@require_api_key
def get_rate_limiter_statistics():
    """Get rate limiter statistics"""
    try:
        stats = rate_limiter.get_statistics()
        return jsonify(stats), 200
    except Exception as e:
        return jsonify({
            'error': {
                'code': 'INTERNAL_ERROR',
                'message': str(e)
            }
        }), 500


@app.errorhandler(404)
def not_found(error):
    """404 error handler"""
    return jsonify({
        'error': {
            'code': 'NOT_FOUND',
            'message': 'Endpoint not found'
        }
    }), 404


@app.errorhandler(500)
def internal_error(error):
    """500 error handler"""
    return jsonify({
        'error': {
            'code': 'INTERNAL_ERROR',
            'message': 'Internal server error'
        }
    }), 500


def initialize_app():
    """Initialize application components"""
    print("🚀 Initializing Claude Stealth API System...")

    # Initialize proxy pool with some demo proxies
    demo_proxies = [
        {
            'host': '127.0.0.1',
            'port': 8080,
            'country': 'US',
            'provider': 'datacenter'
        }
    ]

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    # Initialize components
    loop.run_until_complete(proxy_manager.initialize_proxy_pool(demo_proxies))
    loop.run_until_complete(session_manager.start())

    print("✅ Stealth API System initialized successfully!")
    print("📊 Dashboard available at: http://localhost:5000")
    print("🔑 API Key for testing: sk_test_demo123")


if __name__ == '__main__':
    initialize_app()
    app.run(host='0.0.0.0', port=5000, debug=True)
