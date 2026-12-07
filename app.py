import os
import subprocess

from dotenv import load_dotenv

load_dotenv()

from app import create_app
from app.models import Role

app = create_app()

HERE = os.path.dirname(os.path.abspath(__file__))
CERT_SCRIPT = os.path.join(HERE, 'scripts', 'generate_cert.sh')


def https_certificate(config):
    """The (cert, key) pair for HTTPS, created on the first run so no setup step is needed."""
    cert, key = config['SSL_CERT_FILE'], config['SSL_KEY_FILE']
    if os.path.isfile(cert) and os.path.isfile(key):
        return cert, key
    default = os.path.join(HERE, 'certs')
    if os.path.dirname(cert) != default or os.path.dirname(key) != default:
        raise SystemExit(f'No HTTPS certificate at {cert} / {key}. Check SSL_CERT_FILE and SSL_KEY_FILE in .env.')
    print('No HTTPS certificate yet: creating a self-signed one in certs/ ...')
    if subprocess.run(['bash', CERT_SCRIPT]).returncode != 0:
        raise SystemExit('Could not create the certificate (is openssl installed?). Run: bash scripts/generate_cert.sh')
    return cert, key


if __name__ == '__main__':
    port = int(os.getenv('FLASK_PORT') or '4030')
    ssl_context = https_certificate(app.config) if app.config['USE_HTTPS'] else None
    app.run(host='0.0.0.0', port=port, debug=app.debug, ssl_context=ssl_context)
