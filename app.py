from flask import Flask
from flask_wtf import CSRFProtect
from config import close_db
from routes.etudiant import etudiant_bp
from routes.guichetier import guichetier_bp
from routes.admin import admin_bp

app = Flask(__name__)
app.secret_key = 'sujet8-esp-glsi-2026'   # à changer en production

# Fermeture de la connexion DB après chaque requête
app.teardown_appcontext(close_db)

# -------------------------------------------------------
# Protection CSRF (fournit csrf_token() utilisé dans ticket.html)
# -------------------------------------------------------
csrf = CSRFProtect(app)

# guichetier_bp est une API JSON pure (appelée en fetch() depuis
# l'interface guichetier de Ndeye Maguette), pas un formulaire HTML
# classique — on l'exempte de la vérification CSRF.
csrf.exempt(guichetier_bp)

# -------------------------------------------------------
# Authentification (Flask-Login)
# -------------------------------------------------------
# ⚠️ TEMPORAIRE : routes/auth_temp.py en attendant que le vrai module de
# Ndeye Fatou soit converti en mysql.connector (le sien est en
# Flask-SQLAlchemy avec un schéma différent — voir message à l'équipe).
from routes.auth_temp import init_auth
init_auth(app)

# Enregistrement des blueprints
app.register_blueprint(etudiant_bp)
app.register_blueprint(guichetier_bp)
app.register_blueprint(admin_bp)


if __name__ == '__main__':
    app.run(debug=True)
