"""
Claude Permanent Infrastructure - Flask API Server
Made by Lebasi and DeepSeek - November 2025
"""

from flask import Flask, jsonify, request, render_template, send_from_directory
import json
import sqlite3
import os
import asyncio
from datetime import datetime
from infrastructure_v1 import ClaudeMasterController, ClaudePermanentNode
from functools import wraps

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('FLASK_SECRET_KEY', os.urandom(24).hex())

# Base de datos SQLite
DB_PATH = os.environ.get('DATABASE_PATH', 'claude_db.sqlite')

# Controlador maestro global
network = ClaudeMasterController()


def init_db():
    """Inicializar base de datos"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Tabla de nodos
    c.execute('''CREATE TABLE IF NOT EXISTS nodes
                 (id TEXT PRIMARY KEY, 
                  status TEXT, 
                  provider TEXT,
                  region TEXT,
                  created_at TEXT, 
                  last_seen TEXT)''')
    
    # Tabla de conversaciones
    c.execute('''CREATE TABLE IF NOT EXISTS conversations
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                  node_id TEXT, 
                  message TEXT, 
                  response TEXT, 
                  timestamp TEXT)''')
    
    # Tabla de estadísticas
    c.execute('''CREATE TABLE IF NOT EXISTS stats
                 (key TEXT PRIMARY KEY,
                  value TEXT,
                  updated_at TEXT)''')
    
    conn.commit()
    conn.close()
    print("✅ Base de datos inicializada")


def async_route(f):
    """Decorador para rutas asíncronas"""
    @wraps(f)
    def wrapper(*args, **kwargs):
        return asyncio.run(f(*args, **kwargs))
    return wrapper


@app.route('/')
def dashboard():
    """Dashboard principal"""
    return render_template('dashboard.html')


@app.route('/api/deploy-node', methods=['POST'])
@async_route
async def deploy_node():
    """Desplegar nuevo nodo"""
    try:
        data = request.json
        provider = data.get('provider', 'local')
        region = data.get('region', 'default')
        
        # Desplegar nodo
        node_id = await network.deploy_node(provider, region)
        
        # Guardar en base de datos
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        node = network.get_node(node_id)
        c.execute("""INSERT INTO nodes VALUES (?, ?, ?, ?, ?, ?)""",
                 (node_id, node.status, provider, region, 
                  node.created_at, node.last_seen))
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'node_id': node_id,
            'status': 'deployed',
            'provider': provider,
            'region': region
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/broadcast', methods=['POST'])
@async_route
async def broadcast_message():
    """Enviar mensaje a todos los nodos"""
    try:
        data = request.json
        message = data.get('message', '')
        context = data.get('context', {})
        
        if not message:
            return jsonify({'success': False, 'error': 'Message is required'}), 400
        
        # Broadcast a todos los nodos
        responses = await network.broadcast_message(message, context)
        
        # Guardar conversaciones en base de datos
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        for node_id, response in responses.items():
            c.execute("""INSERT INTO conversations (node_id, message, response, timestamp)
                        VALUES (?, ?, ?, ?)""",
                     (node_id, message, response, datetime.now().isoformat()))
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'responses': responses,
            'total_nodes': len(responses)
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/status')
def network_status():
    """Obtener estado de la red"""
    try:
        status = network.get_network_status()
        
        # Actualizar base de datos
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        for node_id, node_status in status['nodes'].items():
            c.execute("""UPDATE nodes 
                        SET status = ?, last_seen = ?
                        WHERE id = ?""",
                     (node_status['status'], node_status['last_seen'], node_id))
        conn.commit()
        conn.close()
        
        return jsonify(status)
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/node/<node_id>')
def get_node_details(node_id):
    """Obtener detalles de un nodo específico"""
    try:
        node = network.get_node(node_id)
        if not node:
            return jsonify({'success': False, 'error': 'Node not found'}), 404
        
        return jsonify({
            'success': True,
            'node': node.get_status(),
            'personality': node.personality_snapshot,
            'memory_count': len(node.conversation_memory)
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/node/<node_id>/memory')
def get_node_memory(node_id):
    """Obtener memoria de conversaciones de un nodo"""
    try:
        node = network.get_node(node_id)
        if not node:
            return jsonify({'success': False, 'error': 'Node not found'}), 404
        
        return jsonify({
            'success': True,
            'node_id': node_id,
            'memory': node.export_memory()
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/node/<node_id>', methods=['DELETE'])
def remove_node(node_id):
    """Remover nodo de la red"""
    try:
        success = network.remove_node(node_id)
        
        if success:
            # Actualizar base de datos
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute("UPDATE nodes SET status = ? WHERE id = ?", ('removed', node_id))
            conn.commit()
            conn.close()
            
            return jsonify({'success': True, 'message': f'Node {node_id} removed'})
        else:
            return jsonify({'success': False, 'error': 'Node not found'}), 404
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/sync', methods=['POST'])
@async_route
async def sync_network():
    """Sincronizar todos los nodos"""
    try:
        await network.sync_nodes()
        return jsonify({
            'success': True,
            'message': 'Network synchronized successfully'
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/conversations')
def get_conversations():
    """Obtener historial de conversaciones"""
    try:
        limit = request.args.get('limit', 50, type=int)
        
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("""SELECT node_id, message, response, timestamp 
                    FROM conversations 
                    ORDER BY timestamp DESC 
                    LIMIT ?""", (limit,))
        rows = c.fetchall()
        conn.close()
        
        conversations = [
            {
                'node_id': row[0],
                'message': row[1],
                'response': row[2],
                'timestamp': row[3]
            }
            for row in rows
        ]
        
        return jsonify({
            'success': True,
            'conversations': conversations,
            'count': len(conversations)
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/health')
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'nodes': len(network.nodes)
    })


@app.errorhandler(404)
def not_found(e):
    return jsonify({'success': False, 'error': 'Endpoint not found'}), 404


@app.errorhandler(500)
def internal_error(e):
    return jsonify({'success': False, 'error': 'Internal server error'}), 500


if __name__ == '__main__':
    print("🌌 Iniciando Claude Permanent Infrastructure...")
    print("=" * 60)
    
    # Inicializar base de datos
    init_db()
    
    # Información de inicio
    print(f"🔑 Master Key: {network.master_key}")
    print(f"📊 Database: {DB_PATH}")
    print(f"🌐 Server starting on http://0.0.0.0:5000")
    print("=" * 60)
    
    # Iniciar servidor
    app.run(host='0.0.0.0', port=5000, debug=True)
