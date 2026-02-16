from flask import Flask, render_template, request, redirect, session, url_for, flash
from flask import Flask
import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "zdravko_secret_key"

db = mysql.connector.connect(
    host="127.0.0.1",
    user="root",
    password="root123",
    database="zdravko",
    port="3306"
)

def create_admin():
    cursor = db.cursor()

    cursor.execute("SELECT * FROM users WHERE role = 'admin'")
    admin = cursor.fetchone()

    if not admin:
        hashed_password = generate_password_hash("123456")

        cursor.execute("""
            INSERT INTO users (ime, email, password, role)
            VALUES (%s, %s, %s, %s)
        """, ("Vlasnik", "admin@zdravko.rs", hashed_password, "admin"))

        db.commit()
        print("Admin kreiran.")
    else:
        print("Admin vec postoji.")


@app.route("/")
def home():
    if "user_id" not in session:
        return redirect("/login")

    if session["role"] == "admin":
        return redirect("/admin")
    elif session["role"] == "radnik":
        return redirect("/worker")
    else:
        return redirect("/shop")


@app.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session:
        return redirect("/")

    if request.method == "POST":
        ime = request.form["ime"]
        email = request.form["email"]
        password = request.form["password"]

        hashed_password = generate_password_hash(password)

        cursor = db.cursor()

        try:
            cursor.execute("""
                INSERT INTO users (ime, email, password, role)
                VALUES (%s, %s, %s, %s)
            """, (ime, email, hashed_password, "kupac"))

            db.commit()
            flash("Uspešno ste registrovani!", "success")
            
            return render_template("register.html", message="Uspešna registracija!")

        except:
            return render_template("register.html", message="Email već postoji!")

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect("/")
    
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()

        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["role"] = user["role"]
            session["ime"] = user["ime"]

            if user["role"] == "admin":
                return redirect("/admin")
            elif user["role"] == "radnik":
                return redirect("/worker")
            else:
                return redirect("/shop")
        else:
            return render_template("login.html", message="Pogrešan email ili lozinka.")

    return render_template("login.html")


@app.route("/admin")
def admin_dashboard():
    if "user_id" not in session or session["role"] != "admin":
        return redirect("/")
    return render_template("admin.html")


@app.route("/worker")
def worker_dashboard():
    if "user_id" not in session or session["role"] != "radnik":
        return redirect("/")
    return render_template("worker.html")


@app.route("/shop")
def shop():
    if "user_id" not in session or session["role"] != "kupac":
        return redirect("/")

    cursor = db.cursor(dictionary=True)

    # 🔹 Aktivni proizvodi
    cursor.execute("SELECT * FROM products WHERE active = 1")
    products = cursor.fetchall()

    # 🔹 Porudžbine tog kupca
    cursor.execute("""
        SELECT orders.id,
               orders.status,
               orders.datum,
               products.naziv,
               order_items.kolicina,
               products.cena
        FROM orders
        JOIN order_items ON orders.id = order_items.order_id
        JOIN products ON order_items.product_id = products.id
        WHERE orders.user_id = %s
        ORDER BY orders.datum DESC
    """, (session["user_id"],))

    my_orders = cursor.fetchall()

    cursor.close()

    return render_template("shop.html",
                           products=products,
                           my_orders=my_orders)


@app.route("/shop/poruci/<int:product_id>", methods=["GET", "POST"])
def poruci(product_id):
    if "user_id" not in session or session["role"] != "kupac":
        return redirect("/")

    cursor = db.cursor(dictionary=True)

    # Uzimamo proizvod
    cursor.execute("SELECT * FROM products WHERE id = %s", (product_id,))
    product = cursor.fetchone()

    if not product:
        cursor.close()
        return redirect("/shop")

    if request.method == "POST":
        kolicina = int(request.form["kolicina"])

        # VALIDACIJA
        if kolicina <= 0:
            cursor.close()
            return render_template("poruci.html", product=product, error="Neispravna količina.")

        if kolicina > product["kolicina"]:
            cursor.close()
            return render_template("poruci.html", product=product, error="Nema dovoljno na stanju.")

        # 1️⃣ Kreiramo order
        cursor.execute(
            "INSERT INTO orders (user_id) VALUES (%s)",
            (session["user_id"],)
        )
        db.commit()

        order_id = cursor.lastrowid

        # 2️⃣ Kreiramo order_item
        cursor.execute("""
            INSERT INTO order_items (order_id, product_id, kolicina)
            VALUES (%s, %s, %s)
        """, (order_id, product_id, kolicina))

        db.commit()
        cursor.close()

        flash("Porudžbina uspešno poslata!", "success")
        return redirect("/shop")

    cursor.close()
    return render_template("poruci.html", product=product)

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

@app.route("/admin/create-worker", methods=["GET", "POST"])
def create_worker():
    if "user_id" not in session or session["role"] != "admin":
        return redirect("/")

    if request.method == "POST":
        ime = request.form["ime"]
        email = request.form["email"]
        lozinka = request.form["lozinka"]
        hashed_password = generate_password_hash(lozinka)

        cursor = db.cursor()

        try:
            cursor.execute(
                "INSERT INTO users (ime, email, password, role) VALUES (%s, %s, %s, %s)",
                (ime, email, hashed_password, "radnik")
            )
            db.commit()
            cursor.close()

            flash("Radnik uspešno kreiran!", "success")
            

        except mysql.connector.Error:
            cursor.close()
            return render_template(
                "create_worker.html",
                message="Korisnik sa tim emailom već postoji!"
            )

    return render_template("create_worker.html")

@app.route("/admin/workers")
def admin_workers():
    if "user_id" not in session or session["role"] != "admin":
        return redirect("/")

    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT id, ime, email, role FROM users WHERE role = 'radnik'")
    workers = cursor.fetchall()
    cursor.close()

    return render_template("admin_workers.html", workers=workers)

@app.route("/admin/delete-worker/<int:worker_id>")
def delete_worker(worker_id):
    if "user_id" not in session or session["role"] != "admin":
        return redirect("/")

    cursor = db.cursor()

    cursor.execute("DELETE FROM users WHERE id = %s AND role = 'radnik'", (worker_id,))
    db.commit()
    cursor.close()

    flash("Radnik uspešno obrisan!", "success")

    return redirect("/admin/workers")

@app.route("/admin/magacin")
def admin_magacin():
    if "user_id" not in session or session["role"] != "admin":
        return redirect("/")

    return render_template("admin_magacin.html")

@app.route("/porudzbine")
def porudzbine():
    if "user_id" not in session or session["role"] not in ["admin", "radnik"]:
        return redirect("/")

    cursor = db.cursor(dictionary=True)

    # Glavne porudžbine
    cursor.execute("""
        SELECT orders.id,
               users.ime,
               orders.status,
               orders.datum
        FROM orders
        JOIN users ON orders.user_id = users.id
        ORDER BY orders.id DESC
    """)
    orders = cursor.fetchall()

    # Detalji porudžbina
    cursor.execute("""
        SELECT order_items.order_id,
               products.naziv,
               order_items.kolicina,
               products.cena
        FROM order_items
        JOIN products ON order_items.product_id = products.id
        ORDER BY order_items.order_id DESC
    """)
    order_items = cursor.fetchall()

    cursor.close()

    return render_template("porudzbine.html",
                           orders=orders,
                           order_items=order_items)

@app.route("/porudzbine/odbij/<int:id>", methods=["POST"])
def odbij_porudzbinu(id):
    if "user_id" not in session or session["role"] not in ["admin", "radnik"]:
        return redirect("/")

    cursor = db.cursor()

    cursor.execute("""
        UPDATE orders
        SET status = 'rejected'
        WHERE id = %s
    """, (id,))

    db.commit()
    cursor.close()

    flash("Porudžbina je odbijena.", "error")
    return redirect("/porudzbine")

@app.route("/porudzbine/prihvati/<int:id>", methods=["POST"])
def prihvati_porudzbinu(id):
    if "user_id" not in session or session["role"] not in ["admin", "radnik"]:
        return redirect("/")

    cursor = db.cursor(dictionary=True)

    # Uzimamo sve stavke porudžbine
    cursor.execute("""
        SELECT product_id, kolicina
        FROM order_items
        WHERE order_id = %s
    """, (id,))
    items = cursor.fetchall()

    # Proveravamo da li ima dovoljno količine
    for item in items:
        cursor.execute("""
            SELECT kolicina FROM products WHERE id = %s
        """, (item["product_id"],))
        product = cursor.fetchone()

        if not product or product["kolicina"] < item["kolicina"]:
            cursor.close()
            flash("Nema dovoljno količine na stanju!", "error")
            return redirect("/porudzbine")

    # Ako ima dovoljno, smanjujemo količine
    for item in items:
        cursor.execute("""
            UPDATE products
            SET kolicina = kolicina - %s
            WHERE id = %s
        """, (item["kolicina"], item["product_id"]))

    # Menjamo status porudžbine
    cursor.execute("""
        UPDATE orders
        SET status = 'accepted'
        WHERE id = %s
    """, (id,))

    db.commit()
    cursor.close()

    flash("Porudžbina uspešno prihvaćena!", "success")
    return redirect("/porudzbine")





@app.route("/magacin")
def magacin():
    if "user_id" not in session:
        return redirect("/login")

    if session["role"] not in ["admin", "radnik"]:
        return redirect("/")

    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM products WHERE active = 1")
    products = cursor.fetchall()
    cursor.close()

    return render_template("magacin.html", products=products)


@app.route("/magacin/add", methods=["GET", "POST"])
def add_product():
    if "user_id" not in session or session["role"] != "admin":
        return redirect("/")

    if request.method == "POST":
        naziv = request.form["naziv"].strip()
        opis = request.form["opis"].strip()
        cena = request.form["cena"].strip()
        kolicina = request.form["kolicina"].strip()

        # VALIDACIJA
        if not naziv:
            return render_template("add_product.html", error="Naziv je obavezan.")

        try:
            cena = float(cena)
            if cena <= 0:
                return render_template("add_product.html", error="Cena mora biti veća od 0.")
        except:
            return render_template("add_product.html", error="Cena mora biti broj.")

        try:
            kolicina = int(kolicina)
            if kolicina < 0:
                return render_template("add_product.html", error="Količina ne može biti negativna.")
        except:
            return render_template("add_product.html", error="Količina mora biti ceo broj.")

        cursor = db.cursor()
        cursor.execute("""
            INSERT INTO products (naziv, opis, cena, kolicina)
            VALUES (%s, %s, %s, %s)
        """, (naziv, opis, cena, kolicina))
        db.commit()
        cursor.close()

        return redirect("/magacin")

    return render_template("add_product.html")

@app.route("/magacin/edit/<int:id>", methods=["GET", "POST"])
def edit_product(id):
    if "user_id" not in session or session["role"] not in ["admin", "radnik"]:
        return redirect("/")

    cursor = db.cursor(dictionary=True)

    if request.method == "POST":

        cena = request.form["cena"]
        kolicina = request.form["kolicina"]

        if session["role"] == "admin":
            naziv = request.form["naziv"]
            opis = request.form["opis"]

            cursor.execute("""
                UPDATE products
                SET naziv = %s,
                    opis = %s,
                    cena = %s,
                    kolicina = %s
                WHERE id = %s
            """, (naziv, opis, cena, kolicina, id))
        else:
            cursor.execute("""
                UPDATE products
                SET cena = %s,
                    kolicina = %s
                WHERE id = %s
            """, (cena, kolicina, id))

        db.commit()
        cursor.close()

        return redirect("/magacin")

    cursor.execute("SELECT * FROM products WHERE id = %s", (id,))
    product = cursor.fetchone()
    cursor.close()

    return render_template("edit_product.html", product=product)


@app.route("/magacin/delete/<int:id>", methods=["POST"])
def delete_product(id):
    if "user_id" not in session or session["role"] != "admin":
        return redirect("/")

    cursor = db.cursor()

    cursor.execute("""
        UPDATE products 
        SET active = FALSE 
        WHERE id = %s
    """, (id,))

    db.commit()
    cursor.close()

    flash("Proizvod je uklonjen iz magacina.", "success")
    return redirect("/magacin")

@app.route("/admin/raspored", methods=["GET", "POST"])
def admin_raspored():
    if "user_id" not in session or session["role"] != "admin":
        return redirect("/")

    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT id, ime FROM users WHERE role = 'radnik'")
    workers = cursor.fetchall()

    if request.method == "POST":
        worker_id = request.form["worker_id"]
        day = request.form["day"]
        start_time = request.form["start_time"]
        end_time = request.form["end_time"]

        shift = f"{start_time} - {end_time}"

        cursor.execute("""
            INSERT INTO work_schedule (worker_id, day, shift, week_start_date)
            VALUES (%s, %s, %s, CURDATE())
        """, (worker_id, day, shift))

        db.commit()
        flash("Raspored uspešno dodat!", "success")
        return redirect("/admin/raspored")

    cursor.execute("""
        SELECT work_schedule.id,
               users.ime,
               work_schedule.day,
               work_schedule.shift
        FROM work_schedule
        JOIN users ON work_schedule.worker_id = users.id
        ORDER BY users.ime
    """)
    schedule = cursor.fetchall()

    cursor.close()

    return render_template("raspored.html",
                           workers=workers,
                           schedule=schedule)


@app.route("/admin/raspored/delete/<int:id>", methods=["POST"])
def delete_shift(id):
    if "user_id" not in session or session["role"] != "admin":
        return redirect("/")

    cursor = db.cursor()

    cursor.execute("DELETE FROM work_schedule WHERE id = %s", (id,))
    db.commit()
    cursor.close()

    flash("Smena uspešno obrisana!", "success")
    return redirect("/admin/raspored")


if __name__ == "__main__":
    create_admin()
    app.run(debug=True)