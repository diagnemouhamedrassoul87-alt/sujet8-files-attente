from flask import Blueprint, jsonify, redirect, url_for, render_template
from flask_login import login_required, current_user
from app import db
from models import Ticket, Guichet, SessionGuichet
from datetime import datetime
from functools import wraps

ticket_bp = Blueprint('ticket', __name__)

# Décorateur : restreindre l'accès aux étudiants uniquement
def etudiant_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if current_user.profil != 'etudiant':
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated

# UC1 — Prendre un ticket
@ticket_bp.route('/ticket/prendre', methods=['POST'])
@login_required
@etudiant_required
def prendre_ticket():
    session_ouverte = SessionGuichet.query.filter_by(statut='ouverte').first()
    if not session_ouverte:
        return jsonify({'erreur': 'Aucun guichet disponible actuellement'}), 400

    ticket_actif = Ticket.query.filter(
        Ticket.id_etudiant == current_user.id_utilisateur,
        Ticket.statut.in_(['en_attente', 'en_cours'])
    ).first()
    if ticket_actif:
        return jsonify({'erreur': 'Vous avez déjà un ticket actif'}), 400

    dernier = Ticket.query.filter_by(id_guichet=session_ouverte.id_guichet).count()
    nouveau_ticket = Ticket(
        numero=dernier + 1,
        id_etudiant=current_user.id_utilisateur,
        id_guichet=session_ouverte.id_guichet,
        statut='en_attente',
        heure_creation=datetime.now()
    )
    db.session.add(nouveau_ticket)
    db.session.commit()
    return jsonify({'numero': nouveau_ticket.numero, 'statut': 'en_attente'}), 201

# UC2 — Consulter sa position dans la file
@ticket_bp.route('/ticket/position', methods=['GET'])
@login_required
@etudiant_required
def consulter_position():
    ticket = Ticket.query.filter(
        Ticket.id_etudiant == current_user.id_utilisateur,
        Ticket.statut.in_(['en_attente', 'en_cours'])
    ).first()
    if not ticket:
        return jsonify({'message': 'Aucun ticket actif'}), 404

    position = Ticket.query.filter(
        Ticket.id_guichet == ticket.id_guichet,
        Ticket.statut == 'en_attente',
        Ticket.numero < ticket.numero
    ).count() + 1

    return jsonify({
        'numero': ticket.numero,
        'statut': ticket.statut,
        'position': position,
        'temps_attente_estime': position * 5
    })

# Page suivi étudiant
@ticket_bp.route('/etudiant/suivi')
@login_required
@etudiant_required
def page_suivi():
    return render_template('etudiant/suivi.html')