"""
routes/auth_temp.py — Module d'authentification TEMPORAIRE

⚠️ À SUPPRIMER dès que Ndeye Fatou livre son vrai module d'auth (login/rôles).
Ce module respecte les specs de son rapport Semaine 3 pour que le remplacement
soit indolore : même endpoint 'auth.login' / 'auth.logout', même table
UTILISATEUR, même hachage Werkzeug.
"""

from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required, LoginManager, UserMixin
from werkzeug.security import check_password_hash
from config import get_db

auth_bp = Blueprint('auth', __name__)

login_manager = LoginManager()
login_manager.login_view = 'auth.login'


class User(UserMixin):
    """Wrapper Flask-Login autour d'une ligne UTILISATEUR."""
    def __init__(self, row):
        self.id_utilisateur = row['id_utilisateur']
        self.nom = row['nom']
        self.prenom = row['prenom']
        self.email = row['email']
        self.role = row['role']
        self.actif = row['actif']

    def get_id(self):
        return str(self.id_utilisateur)


def init_auth(app):
    """À appeler dans app.py : init_auth(app)"""
    login_manager.init_app(app)
    app.register_blueprint(auth_bp)


@login_manager.user_loader
def load_user(id_utilisateur):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute(
        "SELECT * FROM UTILISATEUR WHERE id_utilisateur = %s",
        (id_utilisateur,)
    )
    row = cursor.fetchone()
    cursor.close()
    return User(row) if row else None


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        mot_de_passe = request.form.get('mot_de_passe')

        db = get_db()
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT * FROM UTILISATEUR WHERE email = %s", (email,))
        row = cursor.fetchone()
        cursor.close()

        # Message générique volontairement identique dans tous les cas d'échec (sécurité)
        if not row or not check_password_hash(row['mot_de_passe'], mot_de_passe):
            flash('Identifiants incorrects.', 'error')
            return redirect(url_for('auth.login'))

        if not row['actif']:
            flash('Ce compte a été désactivé.', 'error')
            return redirect(url_for('auth.login'))

        login_user(User(row))

        # Redirection selon le rôle
        if row['role'] == 'etudiant':
            return redirect(url_for('etudiant.ticket'))
        elif row['role'] == 'guichetier':
            return redirect(url_for('guichetier.dashboard'))
        elif row['role'] == 'administrateur':
            return redirect(url_for('admin.dashboard'))

        return redirect(url_for('auth.login'))

    return render_template('auth/login.html')


@auth_bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Déconnexion réussie.', 'success')
    return redirect(url_for('auth.login'))
