"""Starting point. Run with:  flask --app app run --debug"""
from shop import create_app
from shop.seed import prepare_database

app = create_app()
prepare_database(app)  # creates the database, tables and demo data if missing
