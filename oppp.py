import requests
import sqlite3
import datetime
from flask import Flask, request, jsonify, render_template_string

# ===== إعدادات تليجرام =====
TELEGRAM_TOKEN = "8911924177:AAEdiAzO3AA2tUL8BJiT7UwfGFYUURe8m0E"
OWNER_ID = "5443767126"  # مالك القناة

# ===== إعدادات القناة =====
CHANNEL_USERNAME = "@FFGFF11"
CHANNEL_ID = "-1002211768802"  # يُرجى التأكد من هذا الرقم

app = Flask(__name__)

# ===== قاعدة البيانات =====
def init_db():
    conn = sqlite3.connect('sms_gate.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS logs
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  number TEXT,
                  message TEXT,
                  status TEXT,
                  time TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS subscriptions
                 (user_id TEXT PRIMARY KEY,
                  subscribed INTEGER DEFAULT 0,
                  expiry_date TEXT)''')
    c.execute("INSERT OR IGNORE INTO subscriptions (user_id, subscribed, expiry_date) VALUES (?, ?, ?)",
              (OWNER_ID, 1, "2099-12-31"))
    conn.commit()
    conn.close()

init_db()

# ===== إرسال رسالة إلى تليجرام =====
def send_telegram(chat_id, message):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": chat_id, "text": message, "parse_mode": "HTML"}
    try:
        requests.post(url, data=payload, timeout=5)
    except:
        pass

# ===== التحقق من الاشتراك في القناة =====
def check_channel_subscription(user_id):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getChatMember"
    params = {"chat_id": CHANNEL_ID, "user_id": user_id}
    try:
        response = requests.get(url, params=params, timeout=5)
        data = response.json()
        if data.get('ok'):
            status = data['result']['status']
            if status in ['member', 'administrator', 'creator']:
                return True, "✅ مشترك في القناة"
            else:
                return False, f"❌ غير مشترك في {CHANNEL_USERNAME}"
        return False, "⚠️ فشل التحقق"
    except:
        return False, "❌ خطأ في الاتصال"

# ===== التحقق من الصلاحية =====
def check_subscription(user_id):
    is_subscribed, msg = check_channel_subscription(user_id)
    if not is_subscribed:
        return False, msg
    
    conn = sqlite3.connect('sms_gate.db')
    c = conn.cursor()
    c.execute("SELECT subscribed, expiry_date FROM subscriptions WHERE user_id = ?", (user_id,))
    result = c.fetchone()
    conn.close()
    
    if not result:
        expiry = (datetime.datetime.now() + datetime.timedelta(days=30)).strftime("%Y-%m-%d")
        conn = sqlite3.connect('sms_gate.db')
        c = conn.cursor()
        c.execute("INSERT OR REPLACE INTO subscriptions (user_id, subscribed, expiry_date) VALUES (?, ?, ?)",
                  (user_id, 1, expiry))
        conn.commit()
        conn.close()
        return True, f"✅ اشتراك تلقائي حتى {expiry}"
    
    subscribed, expiry_date = result
    if not subscribed:
        return False, "❌ الاشتراك غير نشط"
    if expiry_date and datetime.datetime.now().strftime("%Y-%m-%d") > expiry_date:
        return False, "⏰ انتهت الصلاحية. اشترك في القناة مرة أخرى."
    return True, "✅ اشتراك نشط"

# ===== إرسال SMS =====
def send_via_gateway(number, message):
    url = "https://textbelt.com/text"
    payload = {"phone": number, "message": message, "key": "textbelt"}
    try:
        response = requests.post(url, data=payload, timeout=10)
        result = response.json()
        return "تم الإرسال ✅" if result.get('success') else f"فشل: {result.get('error')}"
    except:
        return "خطأ في الاتصال ❌"

# ===== واجهة الإرسال =====
@app.route('/send', methods=['POST'])
def send_sms():
    data = request.json
    user_id = data.get('user_id', OWNER_ID)
    number = data.get('number')
    message = data.get('message')
    
    if not number or not message:
        return jsonify({"error": "الرقم والنص مطلوبان"}), 400
    
    is_subscribed, msg = check_subscription(user_id)
    if not is_subscribed:
        send_telegram(user_id, f"🚫 {msg}")
        return jsonify({"error": msg}), 403
    
    status = send_via_gateway(number, message)
    
    conn = sqlite3.connect('sms_gate.db')
    c = conn.cursor()
    c.execute("INSERT INTO logs (number, message, status, time) VALUES (?, ?, ?, ?)",
              (number, message, status, datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    conn.commit()
    conn.close()
    
    send_telegram(OWNER_ID, f"📨 إرسال بواسطة {user_id}\n📞 {number}\n📝 {message}\n📊 {status}")
    return jsonify({"number": number, "status": status})

# ===== عرض السجلات =====
@app.route('/logs', methods=['GET'])
def view_logs():
    conn = sqlite3.connect('sms_gate.db')
    c = conn.cursor()
    c.execute("SELECT * FROM logs ORDER BY id DESC LIMIT 50")
    rows = c.fetchall()
    conn.close()
    
    html = """
    <h2>📜 سجل الإرسال</h2>
    <table border='1' cellpadding='8'>
        <tr><th>ID</th><th>الرقم</th><th>الرسالة</th><th>الحالة</th><th>الوقت</th></tr>
        {% for row in rows %}
        <tr><td>{{ row[0] }}</td><td>{{ row[1] }}</td><td>{{ row[2] }}</td><td>{{ row[3] }}</td><td>{{ row[4] }}</td></tr>
        {% endfor %}
    </table>
    """
    return render_template_string(html, rows=rows)

# ===== التشغيل =====
if __name__ == '__main__':
    send_telegram(OWNER_ID, "🚀 البوت يعمل مع قناة @FFGFF11\n✅ أنت المالك والمشترك الدائم.")
    app.run(host='0.0.0.0', port=5000, debug=True)