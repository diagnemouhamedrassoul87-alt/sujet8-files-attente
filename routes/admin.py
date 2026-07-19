"""
routes/admin.py — Interface administrateur (adapté du travail de Ndeye Fatou)

Adapté de Flask-SQLAlchemy vers mysql.connector pour rester cohérent avec
routes/etudiant.py, routes/guichetier.py et routes/auth_temp.py.

Simplifications par rapport à la version originale de Fatou (à valider en
groupe si besoin de plus de granularité) :
- Pas de table StatistiqueJournaliere séparée : les statistiques sont
  calculées à la volée à partir de la table Ticket, par guichet, pour la
  journée en cours.
- "Guichets ouverts" sur le tableau de bord = guichets ayant une
  SessionGuichet actuellement 'ouverte' (pas juste Guichet.statut).
"""

from datetime import date
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import login_required, current_user
from werkzeug.security import generate_password_hash
from config import get_db

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')


@admin_bp.before_request
def verifier_acces_administrateur():
    """Filtre unique pour tout le blueprint : seul un administrateur peut entrer (TC-04)."""
    if not current_user.is_authenticated:
        return redirect(url_for('auth.login'))
    if current_user.role != 'administrateur':
        abort(403)


# ---------- Tableau de bord ----------

@admin_bp.route('/')
@login_required
def dashboard():
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("""
        SELECT COUNT(DISTINCT id_guichet) AS total
        FROM SessionGuichet WHERE statut = 'ouverte'
    """)
    nb_guichets_ouverts = cursor.fetchone()['total']

    cursor.execute("SELECT COUNT(*) AS total FROM Ticket WHERE statut = 'en_attente'")
    nb_tickets_attente = cursor.fetchone()['total']

    cursor.execute("""
        SELECT COUNT(*) AS total FROM Ticket
        WHERE statut = 'traite' AND DATE(heure_cloture) = CURDATE()
    """)
    nb_tickets_traites_jour = cursor.fetchone()['total']

    cursor.close()
    return render_template(
        'admin/dashboard.html',
        nb_guichets_ouverts=nb_guichets_ouverts,
        nb_tickets_attente=nb_tickets_attente,
        nb_tickets_traites_jour=nb_tickets_traites_jour,
    )


# ---------- Gestion des utilisateurs (CRUD) ----------

@admin_bp.route('/utilisateurs')
@login_required
def liste_utilisateurs():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM Utilisateur ORDER BY nom")
    utilisateurs = cursor.fetchall()
    cursor.close()
    return render_template('admin/utilisateurs.html', utilisateurs=utilisateurs)


@admin_bp.route('/utilisateurs/nouveau', methods=['GET', 'POST'])
@login_required
def creer_utilisateur_route():
    if request.method == 'POST':
        email = request.form['email'].strip().lower()

        db = get_db()
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT id_utilisateur FROM Utilisateur WHERE email = %s", (email,))
        if cursor.fetchone():
            cursor.close()
            flash("Un compte existe déjà avec cet email.", "error")
            return redirect(url_for('admin.creer_utilisateur_route'))

        cursor.execute("""
            INSERT INTO Utilisateur (nom, prenom, email, mot_de_passe, role, actif)
            VALUES (%s, %s, %s, %s, %s, 1)
        """, (
            request.form['nom'],
            request.form['prenom'],
            email,
            generate_password_hash(request.form['mot_de_passe']),
            request.form['role'],
        ))
        nouvel_id = cursor.lastrowid

        # La table Utilisateur seule ne suffit pas : Etudiant/Guichetier/
        # Administrateur ont des contraintes de clé étrangère (ex. SessionGuichet
        # référence Guichetier et Administrateur, Ticket référence Etudiant).
        table_fille = {
            'etudiant': 'Etudiant',
            'guichetier': 'Guichetier',
            'administrateur': 'Administrateur',
        }.get(request.form['role'])
        if table_fille:
            cursor.execute(f"INSERT INTO {table_fille} (id_utilisateur) VALUES (%s)", (nouvel_id,))

        db.commit()
        cursor.close()

        flash(f"Utilisateur {request.form['prenom']} {request.form['nom']} créé avec succès.", "success")
        return redirect(url_for('admin.liste_utilisateurs'))

    return render_template('admin/utilisateur_form.html')


@admin_bp.route('/utilisateurs/<int:id_utilisateur>/desactiver', methods=['POST'])
@login_required
def desactiver_utilisateur(id_utilisateur):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("UPDATE Utilisateur SET actif = 0 WHERE id_utilisateur = %s", (id_utilisateur,))
    db.commit()
    cursor.close()
    flash("Compte désactivé.", "info")
    return redirect(url_for('admin.liste_utilisateurs'))


@admin_bp.route('/utilisateurs/<int:id_utilisateur>/activer', methods=['POST'])
@login_required
def activer_utilisateur(id_utilisateur):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("UPDATE Utilisateur SET actif = 1 WHERE id_utilisateur = %s", (id_utilisateur,))
    db.commit()
    cursor.close()
    flash("Compte réactivé.", "info")
    return redirect(url_for('admin.liste_utilisateurs'))


# ---------- Gestion des guichets ----------

@admin_bp.route('/guichets')
@login_required
def liste_guichets():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM Guichet ORDER BY nom")
    guichets = cursor.fetchall()
    cursor.close()
    return render_template('admin/guichets.html', guichets=guichets)


@admin_bp.route('/guichets/nouveau', methods=['POST'])
@login_required
def creer_guichet():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("INSERT INTO Guichet (nom, statut) VALUES (%s, 'inactif')", (request.form['nom'],))
    db.commit()
    cursor.close()
    flash(f"Guichet « {request.form['nom']} » créé.", "success")
    return redirect(url_for('admin.liste_guichets'))


@admin_bp.route('/guichets/<int:id_guichet>/basculer', methods=['POST'])
@login_required
def basculer_statut_guichet(id_guichet):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT statut FROM Guichet WHERE id_guichet = %s", (id_guichet,))
    guichet = cursor.fetchone()
    if not guichet:
        cursor.close()
        abort(404)
    nouveau_statut = 'inactif' if guichet['statut'] == 'actif' else 'actif'
    cursor.execute("UPDATE Guichet SET statut = %s WHERE id_guichet = %s", (nouveau_statut, id_guichet))
    db.commit()
    cursor.close()
    flash(f"Statut du guichet mis à jour ({nouveau_statut}).", "info")
    return redirect(url_for('admin.liste_guichets'))


# ---------- Supervision des sessions ----------

@admin_bp.route('/sessions')
@login_required
def liste_sessions():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("""
        SELECT s.id_session, s.date_ouverture, g.nom AS guichet_nom,
               u.prenom AS guichetier_prenom, u.nom AS guichetier_nom
        FROM SessionGuichet s
        JOIN Guichet g ON g.id_guichet = s.id_guichet
        JOIN Utilisateur u ON u.id_utilisateur = s.id_guichetier
        WHERE s.statut = 'ouverte'
        ORDER BY s.date_ouverture
    """)
    sessions = cursor.fetchall()
    cursor.close()
    return render_template('admin/sessions.html', sessions=sessions)


@admin_bp.route('/sessions/<int:id_session>/fermer', methods=['POST'])
@login_required
def fermer_session(id_session):
    """Fermeture forcée par l'administrateur (supervision globale, UC5 partagé)."""
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("""
        UPDATE SessionGuichet
        SET statut = 'fermee', date_fermeture = NOW(), id_administrateur = %s
        WHERE id_session = %s
    """, (current_user.id_utilisateur, id_session))
    db.commit()
    cursor.close()
    flash("Session de guichet fermée par l'administrateur.", "info")
    return redirect(url_for('admin.liste_sessions'))


# ---------- Statistiques (calculées à la volée, journée en cours) ----------

@admin_bp.route('/statistiques')
@login_required
def statistiques():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("""
        SELECT
            g.nom AS guichet_nom,
            COUNT(CASE WHEN t.statut = 'traite' THEN 1 END) AS nb_traites,
            AVG(CASE WHEN t.statut = 'traite'
                     THEN TIMESTAMPDIFF(MINUTE, t.heure_appel, t.heure_cloture) END) AS temps_moyen,
            COUNT(CASE WHEN t.statut = 'annule' THEN 1 END) AS nb_annules
        FROM Guichet g
        LEFT JOIN Ticket t ON t.id_guichet = g.id_guichet AND DATE(t.heure_creation) = CURDATE()
        GROUP BY g.id_guichet, g.nom
        ORDER BY g.nom
    """)
    stats = cursor.fetchall()
    cursor.close()
    return render_template('admin/statistiques.html', stats=stats, aujourdhui=date.today())
