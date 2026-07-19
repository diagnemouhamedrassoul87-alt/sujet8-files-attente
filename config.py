import mysql.connector
from flask import g

DB_CONFIG = {
    'host':     'localhost',
    'user':     'root',
    'password': '',          # XAMPP : pas de mot de passe par défaut
    'database': 'sujet8_files_attente',
    'charset':  'utf8mb4',
}


def get_db():
    """Retourne la connexion MySQL pour la requête en cours."""
    if 'db' not in g:
        g.db = mysql.connector.connect(**DB_CONFIG)
    return g.db


def close_db(e=None):
    """Ferme la connexion en fin de requête."""
    db = g.pop('db', None)
    if db is not None:
        db.close()
