import os

from dotenv import load_dotenv

load_dotenv()

from app import create_app
from app.certificate import ensure_certificate
from app.models import Role

app = create_app()

if __name__ == '__main__':
    port = int(os.getenv('FLASK_PORT') or '4030')
    ssl_context = None
    if app.config['USE_HTTPS']:
        # Created on the first run, so HTTPS needs no setup step.
        ssl_context = ensure_certificate(app.config['SSL_CERT_FILE'], app.config['SSL_KEY_FILE'])
    app.run(host='0.0.0.0', port=port, debug=app.debug, ssl_context=ssl_context)
