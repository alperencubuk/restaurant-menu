# Restaurant Menu API

### Requirements:

```
docker
```

### How to Run:

```
cp config/.env.example config/.env
docker compose up --build
```

### Docs:

```
localhost:8000/api/docs
```

### Tests:

Install dependencies:

```
pip install -r requirements/requirements-dev.txt
```

Run all tests with a single command (no database setup required, tests use SQLite):

```
python manage.py test tests --settings=tests.settings
```
