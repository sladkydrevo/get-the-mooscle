from app import app
from config import settings as cfg

if __name__ == "__main__":
    app.run(host=cfg.flask.host, port=cfg.flask.port, debug=cfg.DEBUG)
