# ExamPro – Online Examination System (Flask + SQLite)

## Run
```
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000

## Default admin
- URL: http://127.0.0.1:5000/admin/login
- Email: `admin@exam.com`  Password: `admin123`  (change it in production)

A sample exam is created on first run. Students register at `/register`.
Set a real secret key before deploying: `SECRET_KEY=your-secret python app.py`.
Delete `database/exam.db` to reset everything.
