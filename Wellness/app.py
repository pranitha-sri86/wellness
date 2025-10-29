from flask import Flask, render_template, request, jsonify, redirect, url_for, flash, session, g
from flask_mail import Mail, Message
from werkzeug.security import generate_password_hash, check_password_hash
from openai import OpenAI
from datetime import datetime, timedelta
import sqlite3
import random
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import os

app = Flask(__name__)

# --- TEMP FIX: directly set your key here ---
os.environ["OPENAI_API_KEY"] = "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"

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

app.secret_key = 'wellness_companion_secret_key_2025'

# Email Configuration
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = 'pranithasri86@gmail.com'  # your Gmail
app.config['MAIL_PASSWORD'] = 'xwvt lsaq ipmr qskc'      # your Gmail App Password
app.config['MAIL_DEFAULT_SENDER'] = ('Wellness Companion', 'pranithasri86@gmail.com')

mail = Mail(app)

# Email credentials for smtplib
EMAIL_ADDRESS = app.config['MAIL_USERNAME']
EMAIL_PASSWORD = app.config['MAIL_PASSWORD']
EMAIL_HOST = app.config['MAIL_SERVER']
EMAIL_PORT = app.config['MAIL_PORT']

# Admin email for receiving contact form alerts
ADMIN_EMAIL = 'pranithasri86@gmail.com'

# Database setup
DATABASE = 'wellness.db'

def get_db():
    """Get or create a thread-safe database connection."""
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE, timeout=10, check_same_thread=False)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(exception):
    """Automatically close the DB connection at the end of each request."""
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db():
    """Initialize all tables with safe connection and WAL mode."""
    conn = sqlite3.connect(DATABASE, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Enable WAL (write-ahead logging) for concurrency
    cursor.execute("PRAGMA journal_mode=WAL;")

    # --- Create tables ---
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'user',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS forum_posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author TEXT NOT NULL,
            message TEXT NOT NULL,
            likes INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            completed BOOLEAN DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS contact_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            therapist_name TEXT NOT NULL,
            user_email TEXT,
            user_name TEXT,
            booking_datetime TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS blogs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            author TEXT,
            short_description TEXT,
            full_content TEXT,
            image_url TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS newsletter_subscribers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            role TEXT,
            message TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS challenges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT,
            date TEXT DEFAULT (datetime('now', 'localtime')),
            completed INTEGER DEFAULT 0
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS completed_challenges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            challenge TEXT NOT NULL,
            completed_date TEXT DEFAULT (datetime('now', 'localtime'))
        )
    ''')

    conn.commit()
    conn.close()

def ensure_booking_datetime_column():
    """Ensure booking_datetime column exists - uses direct connection for initialization."""
    conn = sqlite3.connect(DATABASE, timeout=10)
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(bookings)")
    cols = [row[1] for row in cursor.fetchall()]  # column name is at index 1
    if 'booking_datetime' not in cols:
        cursor.execute("ALTER TABLE bookings ADD COLUMN booking_datetime TEXT")
        conn.commit()
        print("✅ Added booking_datetime column to bookings table.")
    else:
        print("ℹ️ booking_datetime column already exists.")
    conn.close()

def populate_blogs_if_empty():
    """Populate blogs table with sample data if empty."""
    conn = sqlite3.connect(DATABASE, timeout=10)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) as count FROM blogs")
    count = cursor.fetchone()['count']

    if count == 0:
        print("📝 Adding extended sample blogs to database...")

        blogs = [
            (
                "5 Mindfulness Techniques for Daily Life",
                "Dr. Sarah Johnson",
                "Simple mindfulness habits to reduce stress and stay grounded in the present moment.",
                """Mindfulness means being fully aware of the present moment without judgment. 
                Try starting your day with 3 minutes of deep breathing, observing your thoughts like passing clouds.
                During meals, practice mindful eating—notice each bite, texture, and taste. 
                These small changes train your brain to focus better, stay calm, and improve your emotional balance.""",
                "https://images.unsplash.com/photo-1553095066-5014bc7b7f2d"
            ),
            (
                "Understanding Anxiety: You're Not Alone",
                "Dr. Michael Chen",
                "Learn what anxiety really is and how to manage it through awareness and coping techniques.",
                """Anxiety is a natural human response to stress, but chronic anxiety can be overwhelming. 
                It often stems from uncertainty, overthinking, or past experiences. 
                Effective strategies include deep breathing, journaling, exercise, and reaching out for support. 
                Remember—seeking help doesn't mean weakness; it means strength and self-awareness.""",
                "https://images.unsplash.com/photo-1529626455594-4ff0802cfb7e"
            ),
            (
                "The Power of Gratitude Journaling",
                "Dr. Emily Rodriguez",
                "Discover how a few minutes of gratitude journaling can rewire your brain for happiness.",
                """Gratitude journaling is one of the simplest and most powerful tools for mental wellness. 
                Each night, write down 3 things you're thankful for—big or small. 
                Over time, this rewires your brain to focus on positivity instead of stress. 
                Research shows that people who journal gratitude regularly report better sleep and stronger emotional resilience.""",
                "https://images.unsplash.com/photo-1515169067865-5387ec356754"
            ),
            (
                "Sleep Hygiene: Your Path to Better Rest",
                "Dr. James Williams",
                "Explore healthy sleep routines to restore your body and mind naturally.",
                """Sleep affects every part of your mental health. 
                A consistent bedtime, screen-free evenings, and avoiding caffeine late in the day are key. 
                Try creating a pre-sleep ritual—dim lights, play calming music, or do light stretches. 
                A rested mind is more productive, emotionally balanced, and creative.""",
                "https://images.unsplash.com/photo-1505691938895-1758d7feb511"
            ),
            (
                "Breaking the Stigma: Talking About Mental Health",
                "Dr. Priya Patel",
                "Why open conversations about mental health matter more than ever.",
                """Mental health struggles are common but often hidden due to stigma. 
                Talking about them openly helps normalize the conversation and creates a supportive environment. 
                Whether you're sharing your experience or simply listening, you are helping to break cycles of silence and shame.""",
                "https://images.unsplash.com/photo-1504384308090-c894fdcc538d"
            ),
            (
                "Breathing Exercises for Instant Calm",
                "Dr. David Thompson",
                "Quick and easy breathing techniques to relieve stress and anxiety anywhere, anytime.",
                """Your breath is a powerful tool to regulate your nervous system. 
                Try the 4-7-8 technique: inhale for 4 seconds, hold for 7, and exhale for 8. 
                Repeat four times. It slows the heart rate and triggers relaxation. 
                Practice this whenever you feel anxious or before important events.""",
                "https://images.unsplash.com/photo-1523978591478-c753949ff840"
            ),
            (
                "How Nature Boosts Mental Wellness",
                "Dr. Emma Blake",
                "Learn why spending time in nature improves mood and reduces stress.",
                """Nature exposure lowers cortisol levels and improves focus. 
                Even short walks in greenery can boost serotonin and dopamine, the brain's 'feel-good' chemicals. 
                Try outdoor journaling, gardening, or quiet observation of your surroundings to reconnect with your inner calm.""",
                "https://images.unsplash.com/photo-1500530855697-b586d89ba3ee"
            ),
            (
                "Building Emotional Resilience",
                "Dr. Robert Kim",
                "Resilience is not avoiding difficulties but growing stronger through them.",
                """Emotional resilience helps you recover from setbacks faster. 
                It involves positive reframing—seeing challenges as opportunities for learning. 
                Practice self-compassion, seek social support, and maintain perspective. 
                Each challenge faced mindfully strengthens your emotional muscles for the next one.""",
                "https://images.unsplash.com/photo-1500648767791-00dcc994a43e"
            ),
            (
                "Digital Detox: Reclaiming Your Focus in a Hyperconnected World",
                "Dr. Aisha Verma",
                "Practical ways to take control of your screen time and improve mental clarity.",
                """We live in a world of constant notifications, scrolling, and digital noise. 
                While technology connects us, it also drains our focus and increases stress. 
                Start with simple steps — set 'no-phone' hours, keep your phone away before bedtime, 
                and schedule offline breaks daily. 
                Disconnecting for short periods helps you reconnect with yourself and your surroundings.""",
                "https://images.unsplash.com/photo-1519389950473-47ba0277781c"
            ),
            (
                "The Art of Saying No: Setting Healthy Boundaries",
                "Dr. Rachel Moore",
                "Learn how to protect your peace by setting respectful yet firm boundaries.",
                """Saying 'no' is not selfish — it's self-care. Many people struggle with boundaries out of fear of disappointing others. 
                However, constantly saying 'yes' can lead to burnout and resentment. 
                Practice assertive communication and remember, every 'no' to something unnecessary 
                is a 'yes' to your well-being.""",
                "https://images.unsplash.com/photo-1522202176988-66273c2fd55f"
            ),
            (
                "How Music Influences Your Mood and Mind",
                "Dr. Ethan Brown",
                "Explore how different types of music affect emotions, focus, and relaxation.",
                """Music is a universal language that impacts our brain chemistry. 
                Upbeat tunes can energize and motivate, while calm melodies can soothe anxiety and improve focus. 
                Create playlists for your mood — one for productivity, one for relaxation, and one for pure joy. 
                Music therapy is now even used in treating depression and trauma.""",
                "https://images.unsplash.com/photo-1511671782779-c97d3d27a1d4"
            ),
            (
                "Nutrition for the Mind: Foods That Boost Mental Health",
                "Dr. Kavya Iyer",
                "What you eat can directly impact your mood, energy, and focus — here's how.",
                """Brain-friendly foods like leafy greens, berries, and omega-3-rich fish 
                play a vital role in mood regulation and memory. 
                Limit processed sugar and caffeine spikes that cause mood swings. 
                Think of food not just as fuel for your body, but as nourishment for your mind.""",
                "https://images.unsplash.com/photo-1506086679525-9f8c9a05e13c"
            ),
            (
                "Mindful Productivity: Working Smarter, Not Harder",
                "Dr. Sofia Lee",
                "Combine mindfulness with productivity techniques for calm and focus at work.",
                """In a world obsessed with multitasking, mindful productivity brings balance. 
                Start your day with intention, focus on one task at a time, and take short mindful pauses. 
                It's not about doing more, but about doing things with clarity and calm. 
                This approach reduces burnout and enhances creativity.""",
                "https://images.unsplash.com/photo-1504384308090-c894fdcc538d"
            ),
            (
                "The Healing Power of Journaling",
                "Dr. Nathan Brooks",
                "Writing your thoughts can help untangle emotions and heal from stress or trauma.",
                """Journaling helps translate thoughts into words, creating emotional clarity. 
                Try prompts like 'What am I feeling today?' or 'What did I learn from this challenge?'. 
                Over time, journaling becomes a safe space for reflection and emotional release, 
                helping you build resilience and inner peace.""",
                "https://images.unsplash.com/photo-1515879218367-8466d910aaa4"
            )
        ]

        cursor.executemany(
            "INSERT INTO blogs (title, author, short_description, full_content, image_url) VALUES (?, ?, ?, ?, ?)",
            blogs
        )
        conn.commit()
        print("✅ 14 sample blogs inserted successfully!")
    else:
        print("✅ Blogs already exist, skipping population.")

    conn.close()

# Daily challenges
daily_challenges = [
    "Write 3 things you're grateful for today",
    "Practice 5 minutes of deep breathing",
    "Compliment someone genuinely",
    "Take a 15-minute walk in nature",
    "Journal about your feelings",
    "Do a random act of kindness",
    "Listen to calming music for 10 minutes",
    "Take 10 minutes to meditate 🧘‍♀️",
    "Go for a 20-minute walk 🚶‍♂️",
    "Drink 8 glasses of water 💧",
    "Spend 15 minutes reading a book 📚",
    "Take a break from social media 📵",
    "Do 10 deep breathing exercises 🌬️"
]

# Therapists data
therapists = [
    {
        "name": "Dr. Sarah Johnson",
        "specialization": "Anxiety & Stress Management",
        "experience": "12 years",
        "image": "https://i.pravatar.cc/300?img=1",
        "email": "sarah.johnson@wellnesscompanion.com"
    },
    {
        "name": "Dr. Michael Chen",
        "specialization": "Depression & Mood Disorders",
        "experience": "10 years",
        "image": "https://i.pravatar.cc/300?img=13",
        "email": "michael.chen@wellnesscompanion.com"
    },
    {
        "name": "Dr. Emily Rodriguez",
        "specialization": "Trauma & PTSD",
        "experience": "15 years",
        "image": "https://i.pravatar.cc/300?img=5",
        "email": "emily.rodriguez@wellnesscompanion.com"
    },
    {
        "name": "Dr. James Williams",
        "specialization": "Relationship Counseling",
        "experience": "8 years",
        "image": "https://i.pravatar.cc/300?img=12",
        "email": "james.williams@wellnesscompanion.com"
    },
    {
        "name": "Dr. Priya Patel",
        "specialization": "Mindfulness & Meditation",
        "experience": "11 years",
        "image": "https://i.pravatar.cc/300?img=9",
        "email": "priya.patel@wellnesscompanion.com"
    },
    {
        "name": "Dr. David Thompson",
        "specialization": "Career & Life Coaching",
        "experience": "9 years",
        "image": "https://i.pravatar.cc/300?img=14",
        "email": "david.thompson@wellnesscompanion.com"
    }
]

def send_email(to, subject, body, html_body=None):
    """Send email with optional HTML support"""
    msg = MIMEMultipart('alternative')
    msg['Subject'] = subject
    msg['From'] = EMAIL_ADDRESS
    msg['To'] = to

    part1 = MIMEText(body, 'plain')
    msg.attach(part1)

    if html_body:
        part2 = MIMEText(html_body, 'html')
        msg.attach(part2)

    try:
        with smtplib.SMTP(EMAIL_HOST, EMAIL_PORT) as smtp:
            smtp.starttls()
            smtp.login(EMAIL_ADDRESS, EMAIL_PASSWORD)
            smtp.send_message(msg)
        print("✅ Email sent successfully to", to)
        return True
    except Exception as e:
        print("❌ Email error:", e)
        return False

# ---------- ROUTES ----------

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/therapists')
def therapists_page():
    return render_template('therapists.html', therapists=therapists)

@app.route('/book-session', methods=['POST'])
def book_session():
    try:
        data = request.get_json()
        therapist_name = data.get('therapist')
        user_email = data.get('email', '').strip()
        user_name = data.get('name', 'User').strip()
        booking_datetime_str = data.get('booking_datetime', '')

        if not user_email or not user_name or not therapist_name or not booking_datetime_str:
            return jsonify({'success': False, 'message': 'Missing booking information.'}), 400

        try:
            booking_dt = datetime.fromisoformat(booking_datetime_str)
            if booking_dt <= datetime.now():
                return jsonify({'success': False, 'message': 'Please choose a future date and time.'}), 400
        except Exception as e:
            print("DATETIME PARSE ERROR:", e)
            return jsonify({'success': False, 'message': 'Invalid date/time format.'}), 400

        # Save booking
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            'INSERT INTO bookings (therapist_name, user_email, user_name, booking_datetime) VALUES (?, ?, ?, ?)',
            (therapist_name, user_email, user_name, booking_dt.isoformat())
        )
        conn.commit()

        # Email user
        subject = f"Session Booked with {therapist_name} - Wellness Companion"
        body = f"""Dear {user_name},

Your therapy session has been successfully booked!

Therapist: {therapist_name}
Booking Date & Time: {booking_dt.strftime('%B %d, %Y at %I:%M %p')}

If you need to reschedule or cancel, simply reply to this email.

Warm regards,
Wellness Companion Team
"""
        send_email(user_email, subject, body)

        # Notify admin
        admin_subject = f"New Booking: {user_name} with {therapist_name}"
        admin_body = f"New booking details:\n\nName: {user_name}\nEmail: {user_email}\nTherapist: {therapist_name}\nBooking: {booking_dt.isoformat()}\n\n-- Wellness Companion"
        send_email(ADMIN_EMAIL, admin_subject, admin_body)

        return jsonify({
            'success': True,
            'message': f'Session booked successfully with {therapist_name}! Check your email for confirmation.'
        })

    except Exception as e:
        print("❌ BOOKING ERROR:", e)
        return jsonify({'success': False, 'message': 'There was an error booking your session. Please try again.'}), 500

@app.route('/admin/bookings')
def admin_bookings():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM bookings ORDER BY created_at DESC')
    rows = cursor.fetchall()

    bookings = []
    for r in rows:
        booking_dt = r['booking_datetime'] if r['booking_datetime'] else r['created_at']
        try:
            pretty = datetime.fromisoformat(booking_dt).strftime('%B %d, %Y at %I:%M %p')
        except Exception:
            pretty = booking_dt
        bookings.append({
            'id': r['id'],
            'therapist': r['therapist_name'],
            'name': r['user_name'],
            'email': r['user_email'],
            'datetime': pretty,
            'created_at': r['created_at']
        })

    return render_template('admin_bookings.html', bookings=bookings)

@app.route('/contact', methods=['GET', 'POST'])
def contact():
    if request.method == 'POST':
        data = request.get_json()
        name = data.get('name')
        email = data.get('email')
        message = data.get('message')

        # Save to database
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            'INSERT INTO contact_messages (name, email, message) VALUES (?, ?, ?)',
            (name, email, message)
        )
        conn.commit()

        # Send notification to admin
        admin_subject = f"New Contact Form Submission from {name}"
        admin_body = f"""
New contact form submission:

Name: {name}
Email: {email}
Message: {message}

Submitted at: {datetime.now().strftime('%B %d, %Y at %I:%M %p')}
        """
        send_email(ADMIN_EMAIL, admin_subject, admin_body)

        # Send confirmation to user
        user_subject = "We Received Your Message - Wellness Companion"
        user_body = f"""
Dear {name},

Thank you for reaching out to Wellness Companion!

We've received your message and our team will get back to you within 24-48 hours.

Your message:
{message}

If you need immediate assistance, please call our 24/7 hotline: 1-800-WELLNESS

Best regards,
Wellness Companion Team
        """

        user_html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #2e7d32;">📩 Thank You for Contacting Us</h2>
                <p>Dear {name},</p>
                <p>Thank you for reaching out to Wellness Companion!</p>
                <p>We've received your message and our team will get back to you within 24-48 hours.</p>
                <div style="background: #e3f2fd; padding: 15px; border-radius: 8px; margin: 20px 0;">
                    <p><strong>Your message:</strong></p>
                    <p style="font-style: italic;">{message}</p>
                </div>
                <p>If you need immediate assistance, please call our 24/7 hotline: <strong>1-800-WELLNESS</strong></p>
                <p style="margin-top: 30px;">Best regards,<br><strong>Wellness Companion Team</strong></p>
            </div>
        </body>
        </html>
        """

        send_email(email, user_subject, user_body, user_html)

        return jsonify({
            'success': True,
            'message': '📩 Thank you for reaching out. We\'ll get back to you soon! Check your email for confirmation.'
        })

    return render_template('contact.html')

@app.route('/blog')
def blog():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM blogs ORDER BY created_at DESC')
    posts = cursor.fetchall()
    return render_template('blog.html', posts=posts)

@app.route("/blogs/<blog_name>")
def blog_page(blog_name):
    return render_template(f"blogs/{blog_name}.html")

@app.route('/chatbot')
def chatbot():
    return render_template('chatbot.html')

def save_message_to_db(username, role, message):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO chats (username, role, message) VALUES (?, ?, ?)",
                   (username, role, message))
    conn.commit()

@app.route('/chat', methods=['POST'])
def chat():
    data = request.get_json()
    user_message = data.get('message', '')
    username = session.get('username', 'guest')

    save_message_to_db(username, 'user', user_message)

    if 'chat_history' not in session:
        session['chat_history'] = [
            {"role": "system", "content": "You are a kind, empathetic mental health assistant who offers calm and compassionate support."}
        ]

    session['chat_history'].append({"role": "user", "content": user_message})

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=session['chat_history'],
            max_tokens=200,
            temperature=0.8
        )

        bot_message = response.choices[0].message.content
        session['chat_history'].append({"role": "assistant", "content": bot_message})

        save_message_to_db(username, 'assistant', bot_message)

        return jsonify({"response": bot_message})

    except Exception as e:
        print(e)
        return jsonify({"response": "I'm having trouble responding right now. Let's try again later 💛."})

@app.route('/chat_history')
def chat_history():
    username = session.get('username', 'guest')
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT role, message, timestamp FROM chats WHERE username=? ORDER BY timestamp ASC", (username,))
    chats = cursor.fetchall()
    return render_template('chat_history.html', chats=chats)

@app.route('/forum', methods=['GET', 'POST'])
def forum():
    if request.method == 'POST':
        try:
            data = request.get_json()
            author = data.get('author', 'Anonymous')
            message = data.get('message')

            conn = get_db()
            cursor = conn.cursor()

            cursor.execute(
                'INSERT INTO forum_posts (author, message) VALUES (?, ?)',
                (author, message)
            )
            conn.commit()
            post_id = cursor.lastrowid

            cursor.execute('SELECT * FROM forum_posts WHERE id = ?', (post_id,))
            row = cursor.fetchone()

            post = {
                'id': row['id'],
                'author': row['author'],
                'message': row['message'],
                'timestamp': datetime.strptime(
                    row['created_at'], '%Y-%m-%d %H:%M:%S'
                ).strftime('%B %d, %Y at %I:%M %p'),
                'likes': row['likes']
            }

            return jsonify({'success': True, 'post': post})
        
        except sqlite3.OperationalError as e:
            print("⚠️ Database busy:", e)
            return jsonify({'success': False, 'error': 'Database busy, try again'}), 500

    else:
        try:
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM forum_posts ORDER BY created_at DESC')
            rows = cursor.fetchall()

            posts = [
                {
                    'id': row['id'],
                    'author': row['author'],
                    'message': row['message'],
                    'timestamp': datetime.strptime(
                        row['created_at'], '%Y-%m-%d %H:%M:%S'
                    ).strftime('%B %d, %Y at %I:%M %p'),
                    'likes': row['likes']
                }
                for row in rows
            ]

            return render_template('forum.html', posts=posts)

        except sqlite3.OperationalError as e:
            print("⚠️ Database busy:", e)
            return render_template('forum.html', posts=[], error="Database busy, please retry.")

@app.route('/subscribe-newsletter', methods=['POST'])
def subscribe_newsletter():
    data = request.get_json()
    email = data.get('email')
    
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('INSERT INTO newsletter_subscribers (email) VALUES (?)', (email,))
        conn.commit()
        
        # Send welcome email
        subject = "Welcome to Wellness Companion Newsletter!"
        body = f"""
Welcome to the Wellness Companion community!

Thank you for subscribing to our newsletter. You'll now receive:
- Weekly mental health tips and insights
- Latest blog articles and resources
- Exclusive wellness challenges
- Community updates and success stories

We're excited to have you on this journey with us!

Best regards,
Wellness Companion Team

---
To unsubscribe, please reply to this email with "Unsubscribe" in the subject line.
        """
        
        html_body = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #2e7d32;">🌱 Welcome to Wellness Companion!</h2>
                <p>Thank you for subscribing to our newsletter.</p>
                <div style="background: #e8f5e9; padding: 15px; border-radius: 8px; margin: 20px 0;">
                    <p><strong>You'll now receive:</strong></p>
                    <ul>
                        <li>Weekly mental health tips and insights</li>
                        <li>Latest blog articles and resources</li>
                        <li>Exclusive wellness challenges</li>
                        <li>Community updates and success stories</li>
                    </ul>
                </div>
                <p>We're excited to have you on this journey with us!</p>
                <p style="margin-top: 30px;">Best regards,<br><strong>Wellness Companion Team</strong></p>
                <hr style="margin-top: 30px; border: none; border-top: 1px solid #ddd;">
                <p style="font-size: 12px; color: #666;">To unsubscribe, please reply to this email with "Unsubscribe" in the subject line.</p>
            </div>
        </body>
        </html>
        """
        
        send_email(email, subject, body, html_body)
        
        return jsonify({
            'success': True,
            'message': '🎉 Subscription successful! Check your email for a welcome message.'
        })

    except sqlite3.IntegrityError:
        return jsonify({
            'success': False,
            'message': '⚠️ You are already subscribed to our newsletter.'
        })

    except Exception as e:
        print("❌ NEWSLETTER ERROR:", e)
        return jsonify({
            'success': False,
            'message': 'Something went wrong while subscribing. Please try again later.'
        })

@app.route('/dashboard', methods=['GET', 'POST'])
def dashboard():
    if request.method == 'POST':
        data = request.get_json()
        title = data.get('goal')
        
        # Save to database
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('INSERT INTO goals (title) VALUES (?)', (title,))
        conn.commit()
        goal_id = cursor.lastrowid
        
        # Get the created goal
        cursor.execute('SELECT * FROM goals WHERE id = ?', (goal_id,))
        row = cursor.fetchone()
        
        goal = {
            'id': row['id'],
            'title': row['title'],
            'date': datetime.strptime(row['created_at'], '%Y-%m-%d %H:%M:%S').strftime('%B %d, %Y'),
            'completed': bool(row['completed'])
        }
        
        return jsonify({'success': True, 'goal': goal})
    
    # Get all goals from database
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM goals ORDER BY created_at DESC')
    rows = cursor.fetchall()
    
    goals = []
    for row in rows:
        goals.append({
            'id': row['id'],
            'title': row['title'],
            'date': datetime.strptime(row['created_at'], '%Y-%m-%d %H:%M:%S').strftime('%B %d, %Y'),
            'completed': bool(row['completed'])
        })
    
    completed = len([g for g in goals if g['completed']])
    total = len(goals)
    progress = int((completed / total * 100)) if total > 0 else 0
    
    return render_template('dashboard.html', goals=goals, progress=progress)

@app.route("/toggle-goal/<int:goal_id>", methods=["POST"])
def toggle_goal(goal_id):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT completed FROM goals WHERE id = ?", (goal_id,))
    goal = cursor.fetchone()
    if not goal:
        return jsonify({"success": False}), 404

    new_status = not goal["completed"]
    cursor.execute("UPDATE goals SET completed = ? WHERE id = ?", (new_status, goal_id))
    conn.commit()

    # Calculate updated stats
    cursor.execute("SELECT COUNT(*) as total FROM goals")
    total = cursor.fetchone()["total"]

    cursor.execute("SELECT COUNT(*) as completed FROM goals WHERE completed = 1")
    completed = cursor.fetchone()["completed"]

    in_progress = total - completed
    percent = round((completed / total) * 100 if total > 0 else 0, 1)

    return jsonify({
        "success": True,
        "completed": new_status,
        "stats": {
            "total": total,
            "completed": completed,
            "inProgress": in_progress,
            "percent": percent
        }
    })

@app.route('/challenges')
def challenges():
    conn = get_db()
    cursor = conn.cursor()

    today = datetime.now().strftime('%Y-%m-%d')
    pretty_today = datetime.now().strftime('%B %d, %Y')
    day_of_year = datetime.now().timetuple().tm_yday
    challenge_text = daily_challenges[day_of_year % len(daily_challenges)]

    # Check if today's challenge already exists
    cursor.execute("SELECT * FROM challenges WHERE date = ?", (today,))
    challenge = cursor.fetchone()

    if not challenge:
        cursor.execute("""
            INSERT INTO challenges (title, description, date, completed)
            VALUES (?, ?, ?, 0)
        """, (challenge_text, "Take a few moments today to complete this mindfulness activity", today))
        conn.commit()
        cursor.execute("SELECT * FROM challenges WHERE date = ?", (today,))
        challenge = cursor.fetchone()

    # Fetch past challenges (limit to last 5)
    cursor.execute("SELECT * FROM completed_challenges ORDER BY completed_date DESC LIMIT 5")
    past_challenges = cursor.fetchall()

    # Compute streak
    cursor.execute("SELECT completed_date FROM completed_challenges ORDER BY completed_date DESC")
    completed_dates = [datetime.strptime(row['completed_date'], "%Y-%m-%d").date() for row in cursor.fetchall()]
    streak = 0

    if completed_dates:
        streak = 1
        for i in range(1, len(completed_dates)):
            if (completed_dates[i - 1] - completed_dates[i]).days == 1:
                streak += 1
            else:
                break

    return render_template(
        'challenges.html',
        challenge=challenge,
        past_challenges=past_challenges,
        today=pretty_today,
        streak=streak
    )

@app.route('/complete_challenge', methods=['POST'])
def complete_challenge():
    conn = get_db()
    cursor = conn.cursor()

    today = datetime.now().strftime("%Y-%m-%d")

    # Mark today's challenge as completed
    cursor.execute("UPDATE challenges SET completed = 1 WHERE date = ?", (today,))

    # Fetch today's challenge title
    cursor.execute("SELECT title FROM challenges WHERE date = ?", (today,))
    challenge = cursor.fetchone()

    if challenge:
        # Add to completed_challenges if not already added
        cursor.execute("SELECT * FROM completed_challenges WHERE completed_date = ?", (today,))
        already_done = cursor.fetchone()

        if not already_done:
            cursor.execute("""
                INSERT INTO completed_challenges (challenge, completed_date)
                VALUES (?, ?)
            """, (challenge['title'], today))

    conn.commit()

    # Prepare next day's challenge
    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    day_of_year = datetime.now().timetuple().tm_yday + 1
    next_text = daily_challenges[day_of_year % len(daily_challenges)]

    # Check if tomorrow's challenge already exists
    cursor.execute("SELECT * FROM challenges WHERE date = ?", (tomorrow,))
    next_challenge = cursor.fetchone()

    # If not, create tomorrow's challenge
    if not next_challenge:
        cursor.execute("""
            INSERT INTO challenges (title, description, date, completed)
            VALUES (?, ?, ?, 0)
        """, (next_text, "Prepare for tomorrow's wellness activity 🌿", tomorrow))
        conn.commit()

    # Recalculate streak
    cursor.execute("SELECT completed_date FROM completed_challenges ORDER BY completed_date DESC")
    completed_dates = [datetime.strptime(row['completed_date'], "%Y-%m-%d").date() for row in cursor.fetchall()]
    new_streak = 0

    if completed_dates:
        new_streak = 1
        for i in range(1, len(completed_dates)):
            if (completed_dates[i - 1] - completed_dates[i]).days == 1:
                new_streak += 1
            else:
                break

    return jsonify({
        "success": True,
        "next_challenge": next_text,
        "next_date": tomorrow,
        "completed_title": challenge['title'] if challenge else "Challenge",
        "completed_date": today,
        "streak": new_streak
    })

# ---------- USER AUTHENTICATION ----------

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE username=?", (username,))
        user = cursor.fetchone()

        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']

            flash(f'✅ Welcome back, {username}! You have successfully logged in.', 'success')

            if user['role'] == 'admin':
                return redirect(url_for('admin_dashboard'))
            else:
                return redirect(url_for('forum'))
        else:
            flash('❌ Invalid username or password. Please try again.', 'danger')

    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('forum'))

@app.route('/admin')
def admin_dashboard():
    if 'user_id' not in session or session.get('role') != 'admin':
        flash('Unauthorized access!', 'danger')
        return redirect(url_for('login'))

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM bookings")
    bookings = cursor.fetchall()
    cursor.execute("SELECT * FROM blogs")
    blogs = cursor.fetchall()

    return render_template('admin_dashboard.html', bookings=bookings, blogs=blogs)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        hashed_pw = generate_password_hash(password)

        conn = get_db()
        cursor = conn.cursor()

        try:
            cursor.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)", 
                          (username, hashed_pw, 'user'))
            conn.commit()
            flash('🎉 Registration successful! You can now log in.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('⚠️ Username already exists. Please choose another one.', 'danger')

    return render_template('register.html')

# ---------- ERROR HANDLERS ----------

@app.errorhandler(404)
def page_not_found(e):
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_error(e):
    return render_template('500.html'), 500

# ---------- EMAIL TEST ROUTES ----------

@app.route('/test-email')
def test_email():
    success = send_email(
        ADMIN_EMAIL,
        "Flask test email",
        "This is a test email from your Wellness Companion app."
    )
    return "✅ Email sent!" if success else "❌ Failed — check console."

@app.route('/test-mail')
def test_mail():
    try:
        msg = Message(
            'Test Email from Wellness Companion',
            sender=app.config['MAIL_USERNAME'],
            recipients=['pranithasri86@gmail.com']
        )
        msg.body = 'This is a test email sent from Flask!'
        mail.send(msg)
        print("✅ Email sent successfully!")
        return '✅ Email sent successfully!'
    except Exception as e:
        print("❌ Error:", e)
        return f'❌ Error: {e}'

# ---------- MAIN ----------

if __name__ == "__main__":
    with app.app_context():
        init_db()
        ensure_booking_datetime_column()
        populate_blogs_if_empty()
        print("✅ Initialization complete.")

    app.run(debug=True, port=5000)