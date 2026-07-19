from flask import Blueprint

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login')
def login():
    return 'Page login - à compléter par Ndeye Fatou'

@auth_bp.route('/logout')
def logout():
    return 'Logout - à compléter par Ndeye Fatou'

from flask import Blueprint, redirect, url_for
from flask_login import login_user
from app import db

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login')
def login():
    return 'Page login - à compléter par Ndeye Fatou'

@auth_bp.route('/logout')
def logout():
    return 'Logout - à compléter par Ndeye Fatou'

# Route de test temporaire — à supprimer quand Ndeye Fatou intègre son login
@auth_bp.route('/test-login-guichetier')
def test_login_guichetier():
    from models import Utilisateur
    from werkzeug.security import generate_password_hash
    # Créer un guichetier de test s'il n'existe pas
    u = Utilisateur.query.filter_by(email='test.guichetier@esp.sn').first()
    if not u:
        u = Utilisateur(
            nom='Test', prenom='Guichetier',
            email='test.guichetier@esp.sn',
            mot_de_passe_hash=generate_password_hash('1234'),
            profil='guichetier',
            actif=True
        )
        db.session.add(u)
        db.session.commit()
    login_user(u)
    return redirect(url_for('guichetier.dashboard'))