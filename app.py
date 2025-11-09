from flask import Flask, jsonify, send_from_directory, request
from pathlib import Path
import os
import sys
import argparse
import socket
import logging

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

app = Flask(__name__)

# Configure JSON responses to ensure consistent behavior
app.config['JSONIFY_PRETTYPRINT_REGULAR'] = False
app.config['JSON_SORT_KEYS'] = False


@app.route("/")
def serve_smoke_test():
    """
    Serve the smoke-test HTML file located in the same directory as this script.
    This allows preview rendering without relying on Flask static folders.
    """
    base_dir = Path(__file__).resolve().parent
    filename = "test_index.html"
    file_path = base_dir / filename
    if not file_path.is_file():
        return (
            "<h1>Smoke test file not found</h1>"
            "<p>Please ensure <code>test_index.html</code> exists in the application directory.</p>",
            404,
        )
    return send_from_directory(base_dir, filename)


@app.route("/api/health")
def health_check():
    """
    Health check endpoint for automated monitoring.
    Returns a simple JSON indicating the service status.
    """
    return jsonify({"status": "ok"}), 200


def find_free_port():
    """
    Find a free port on localhost by binding to port 0.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("", 0))
        return s.getsockname()[1]


def parse_cli_args():
    """
    Parse command line arguments for host and port.
    """
    parser = argparse.ArgumentParser(description="Run the Carpool Flask server.")
    parser.add_argument(
        "--host",
        type=str,
        default="0.0.0.0",
        help="Host IP address to bind the server (default: 0.0.0.0)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="Port number to bind the server (default: environment variable or random free port)",
    )
    args, unknown = parser.parse_known_args()
    return args.host, args.port


def get_port_from_env():
    """
    Retrieve port from environment variables PREVIEW_SERVER_PORT or PORT if set.
    """
    for env_var in ("PREVIEW_SERVER_PORT", "PORT"):
        port_str = os.getenv(env_var)
        if port_str:
            try:
                port = int(port_str)
                if 1 <= port <= 65535:
                    return port
            except ValueError:
                pass
    return None


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )
    host_arg, port_arg = parse_cli_args()
    port_env = get_port_from_env()
    port = port_arg or port_env or find_free_port()

    logging.info(f"Starting Carpool Flask server on {host_arg}:{port}")
    # Critical: debug=False to avoid multiprocessing semaphore leaks
    app.run(host=host_arg, port=port, debug=False)