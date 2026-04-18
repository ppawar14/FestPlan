import psycopg2

def get_conn():
    return psycopg2.connect(
        dbname="festplan",
        user="poojapawar",
        host="localhost",
        port="5432"
    )
