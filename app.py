from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = 'change-me-in-production-12345'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = "Пожалуйста, войдите в аккаунт, чтобы продолжить."
login_manager.login_message_category = "error"


# ---------------- МОДЕЛИ ----------------

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)

    # Связь с избранным
    favorites = db.relationship('Favorite', backref='user', lazy=True, cascade="all, delete-orphan")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    slug = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.Text)
    image = db.Column(db.String(500))
    products = db.relationship('Product', backref='category', lazy=True)


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    price = db.Column(db.Float, default=0.0)
    unit = db.Column(db.String(20), default='шт')
    in_stock = db.Column(db.Boolean, default=True)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'), nullable=False)
    image = db.Column(db.String(500))
    # Связь с избранным
    favorites = db.relationship('Favorite', backref='product', lazy=True, cascade="all, delete-orphan")


class Favorite(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)


class CallbackRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    comment = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    processed = db.Column(db.Boolean, default=False)


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    address = db.Column(db.Text)
    total_price = db.Column(db.Float, default=0.0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    processed = db.Column(db.Boolean, default=False)
    items = db.relationship('OrderItem', backref='order', lazy=True)
    user = db.relationship('User')


class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    quantity = db.Column(db.Integer, default=1)
    price = db.Column(db.Float, default=0.0)
    product = db.relationship('Product')


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# ---------------- ХЕЛПЕРЫ ----------------
def get_cart():
    return session.get('cart', {})


def save_cart(cart):
    session['cart'] = cart


@app.context_processor
def inject_global_vars():
    cart = get_cart()
    return dict(cart_count=sum(cart.values()), current_user=current_user)


# ---------------- АВТОРИЗАЦИЯ ----------------

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        phone = request.form.get('phone')
        password = request.form.get('password')

        if User.query.filter_by(email=email).first():
            flash('Пользователь с таким email уже существует', 'error')
            return redirect(url_for('register'))

        user = User(name=name, email=email, phone=phone)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        login_user(user)
        flash('Регистрация прошла успешно!', 'success')
        return redirect(url_for('index'))
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(password):
            login_user(user)
            flash('Вы успешно вошли!', 'success')
            return redirect(request.args.get('next') or url_for('index'))
        else:
            flash('Неверный email или пароль', 'error')
    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Вы вышли из аккаунта', 'success')
    return redirect(url_for('index'))


@app.route('/profile')
@login_required
def profile():
    my_orders = Order.query.filter_by(user_id=current_user.id).order_by(Order.created_at.desc()).all()
    return render_template('profile.html', orders=my_orders)


# ---------------- МАГАЗИН ----------------

@app.route('/')
def index():
    categories = Category.query.limit(3).all()
    return render_template('index.html', categories=categories)


@app.route('/catalog')
def catalog():
    search_query = request.args.get('q', '').strip()
    categories = Category.query.all()

    if search_query:
        # Разбиваем запрос на слова
        search_terms = [term.lower() for term in search_query.split()]

        # Достаем ВСЕ товары из базы
        all_products = Product.query.all()
        products = []

        # Проверяем каждый товар вручную через Python (он отлично понимает русский язык)
        for p in all_products:
            name_lower = p.name.lower()
            desc_lower = p.description.lower() if p.description else ""

            # Если ВСЕ слова из запроса есть в названии или описании — добавляем товар
            if all(term in name_lower or term in desc_lower for term in search_terms):
                products.append(p)
    else:
        products = Product.query.all()

    return render_template('catalog.html', categories=categories, products=products, search_query=search_query)
@app.route('/product/<int:product_id>')
def product_detail(product_id):
    product = Product.query.get_or_404(product_id)
    # Находим похожие товары из этой же категории (до 4 штук)
    related = Product.query.filter(Product.category_id == product.category_id, Product.id != product.id).limit(4).all()
    return render_template('product.html', product=product, related=related)

@app.route('/category/<slug>')
def category_view(slug):
    cat = Category.query.filter_by(slug=slug).first_or_404()
    search_query = request.args.get('q', '').strip()
    if search_query:
        search_terms = search_query.split()
        query = Product.query.filter(Product.category_id == cat.id)
        for term in search_terms:
            query = query.filter((Product.name.ilike(f'%{term}%')) | (Product.description.ilike(f'%{term}%')))
        products = query.all()
    else:
        products = cat.products
    return render_template('catalog.html', categories=Category.query.all(), products=products, active_category=cat,
                           search_query=search_query)


# --- ИЗБРАННОЕ ---

@app.route('/favorites')
@login_required
def favorites():
    # Получаем все избранные товары текущего пользователя
    fav_items = Favorite.query.filter_by(user_id=current_user.id).all()
    products = [item.product for item in fav_items]
    return render_template('favorites.html', products=products)


@app.route('/favorite/toggle/<int:product_id>', methods=['POST'])
@login_required
def toggle_favorite(product_id):
    product = Product.query.get_or_404(product_id)
    fav = Favorite.query.filter_by(user_id=current_user.id, product_id=product.id).first()

    if fav:
        db.session.delete(fav)
        status = 'removed'
    else:
        db.session.add(Favorite(user_id=current_user.id, product_id=product.id))
        status = 'added'

    db.session.commit()

    # Если запрос через JS (AJAX), возвращаем JSON
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.is_json:
        return jsonify({'status': status})

    return redirect(request.referrer or url_for('catalog'))


# --- КОРЗИНА ---

@app.route('/cart')
def cart_view():
    cart = get_cart()
    cart_items = []
    total = 0
    for product_id, qty in cart.items():
        product = Product.query.get(int(product_id))
        if product:
            subtotal = product.price * qty
            total += subtotal
            cart_items.append({'product': product, 'qty': qty, 'subtotal': subtotal})
    return render_template('cart.html', cart_items=cart_items, total=total)


@app.route('/cart/add/<int:product_id>', methods=['POST'])
def cart_add(product_id):
    product = Product.query.get_or_404(product_id)
    cart = get_cart()
    pid = str(product_id)
    cart[pid] = cart.get(pid, 0) + 1
    save_cart(cart)
    flash(f'Товар "{product.name}" добавлен в корзину!', 'success')
    return redirect(request.referrer or url_for('catalog'))


@app.route('/cart/update', methods=['POST'])
def cart_update():
    cart = get_cart()
    data = request.get_json()
    if data and 'id' in data and 'action' in data:
        pid = str(data['id'])
        action = data['action']
        if action == 'plus':
            cart[pid] = cart.get(pid, 0) + 1
        elif action == 'minus':
            if cart.get(pid, 0) > 1:
                cart[pid] -= 1
            else:
                cart.pop(pid, None)
        save_cart(cart)
        return jsonify({'ok': True})
    return redirect(url_for('cart_view'))


@app.route('/cart/remove/<int:product_id>')
def cart_remove(product_id):
    cart = get_cart()
    cart.pop(str(product_id), None)
    save_cart(cart)
    return redirect(url_for('cart_view'))


@app.route('/checkout', methods=['POST'])
@login_required
def checkout():
    cart = get_cart()
    if not cart:
        return redirect(url_for('catalog'))

    name = request.form.get('name')
    phone = request.form.get('phone')
    address = request.form.get('address')

    total = 0
    order_items = []
    for product_id, qty in cart.items():
        product = Product.query.get(int(product_id))
        if product:
            total += product.price * qty
            order_items.append(OrderItem(product_id=product.id, quantity=qty, price=product.price))

    new_order = Order(user_id=current_user.id, name=name, phone=phone, address=address, total_price=total,
                      items=order_items)
    db.session.add(new_order)
    db.session.commit()

    session.pop('cart', None)
    flash('Ваш заказ успешно оформлен!', 'success')
    return redirect(url_for('profile'))


# --- ОСТАЛЬНОЕ ---

@app.route('/api/callback', methods=['POST'])
def callback():
    data = request.get_json() or request.form
    name = (data.get('name') or '').strip()
    phone = (data.get('phone') or '').strip()
    comment = (data.get('comment') or '').strip()
    if not name or not phone:
        return jsonify({'ok': False, 'error': 'Заполните имя и телефон'}), 400
    req = CallbackRequest(name=name, phone=phone, comment=comment)
    db.session.add(req)
    db.session.commit()
    return jsonify({'ok': True, 'message': 'Заявка принята! Мы перезвоним.'})


@app.route('/admin')
def admin():
    requests_list = CallbackRequest.query.order_by(CallbackRequest.created_at.desc()).all()
    orders = Order.query.order_by(Order.created_at.desc()).all()
    return render_template('admin.html', requests=requests_list, orders=orders)


@app.route('/admin/process/<int:req_id>', methods=['POST'])
def process_request(req_id):
    req = CallbackRequest.query.get_or_404(req_id)
    req.processed = True
    db.session.commit()
    return redirect(url_for('admin'))


@app.route('/admin/order/<int:order_id>', methods=['POST'])
def process_order(order_id):
    order = Order.query.get_or_404(order_id)
    order.processed = True
    db.session.commit()
    return redirect(url_for('admin'))


# ---------------- ИНИЦИАЛИЗАЦИЯ ----------------
def seed_data():
    if Category.query.first(): return
    cats = [
        Category(name='Метизы и Анкеры', slug='metizy', description='Болты, гайки, шайбы, анкерные болты.',
                 image='https://images.unsplash.com/photo-1504917595217-d4dc5ebe6122?w=800&q=80'),
        Category(name='Саморезы и Дюбели', slug='samorezy', description='Крепёж для гипсокартона, дерева, бетона.',
                 image='https://images.unsplash.com/photo-1586864387967-d02ef85d93e8?w=800&q=80'),
        Category(name='Скобяные изделия', slug='skobyanye', description='Ручки, петли, замки, фурнитура.',
                 image='https://images.unsplash.com/photo-1621905251189-08b45d6a269e?w=800&q=80'),
    ]
    db.session.add_all(cats)
    db.session.commit()
    products = [
        Product(name='Анкерный болт М10х100', price=35.5, unit='шт', category_id=cats[0].id,
                description='Клиновой анкер для бетона, оцинкованный.',image='https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcQt8dX-RmXcY-isU0nl8DGKKUYcHdFOOjoSVXeva0oyeRnH1JgUyBWknVY&s=10',),

        Product(name='Болт М8х60 DIN 933', price=12.0, unit='шт', category_id=cats[0].id,
                description='Болт с полной резьбой, класс прочности 8.8.',image='https://user51928.clients-cdnnow.ru/upload/iblock/a2e/din_933_a4-80.jpg'),
        Product(name='Гайка М8 DIN 934', price=4.5, unit='шт', category_id=cats[0].id,
                description='Гайка шестигранная оцинкованная.',image='https://user51928.clients-cdnnow.ru/upload/iblock/c90/din_934_a2.jpg'),
        Product(name='Саморез по дереву 4.2х75', price=2.8, unit='шт', category_id=cats[1].id,
                description='Оцинкованный, потайная головка.', image='https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcQLGFqI17cVhtAvQ9vjMpdFpPn0KL1KfnwZPoZLl4pg86bLBvy23c1zc60&s=10'),
        Product(name='Дюбель-гвоздь 6х40', price=1.9, unit='шт', category_id=cats[1].id,
                description='Для быстрого монтажа в бетон.',image='https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcSxVYZyWdhjwdpLjElI6K_kUcrAYq2wcrcUkIWTDjY59A&s=10'),
        Product(name='Петля дверная универсальная', price=180.0, unit='компл', category_id=cats[2].id,
                description='Универсальная, сталь, хром.',image='https://palladium.ru/upload/iblock/d9d/%D0%BF%D0%B5%D1%82%D0%BB%D1%8F%20%D0%B4%D0%B2%D0%B5%D1%80%D0%BD%D0%B0%D1%8F%20Palladium%20N%20500%20A-S-4%20CP.jpg'),
        Product(name='Ручка дверная нажимная', price=850.0, unit='компл', category_id=cats[2].id,
                description='Алюминий, матовый никель.',image='https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcT_HcfbHnEb66hOhF_Hd7ys4Y55sbH95d1cIv9gg203ng&s=10'),
    ]
    db.session.add_all(products)
    db.session.commit()


with app.app_context():
    db.create_all()
    seed_data()

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)