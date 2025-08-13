from datetime import datetime
from app import db, login_manager
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(10), default='user', nullable=False)  # 'user' or 'admin'
    bookings = db.relationship('Booking', backref='user', lazy='dynamic')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
        
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def is_admin(self):
        return self.role == 'admin'
    
    def __repr__(self):
        return f'<User {self.username}>'

class Car(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    make = db.Column(db.String(50), nullable=False)
    model = db.Column(db.String(50), nullable=False)
    year = db.Column(db.Integer, nullable=False)
    price_per_day = db.Column(db.Float, nullable=False)
    available_quantity = db.Column(db.Integer, default=1, nullable=False)
    description = db.Column(db.Text, nullable=True)
    image_url = db.Column(db.String(200), nullable=True)
    bookings = db.relationship('Booking', backref='car', lazy='dynamic')
    
    def __repr__(self):
        return f'<Car {self.make} {self.model} ({self.year})>'
    
    def is_available(self, start_date, end_date):
        """Check if car is available for the given date range"""
        # Count active bookings for this car in the date range
        active_bookings = Booking.query.filter(
            Booking.car_id == self.id,
            Booking.status != 'cancelled',
            ~((Booking.end_date < start_date) | (Booking.start_date > end_date))
        ).count()
        
        # Car is available if booked count is less than available quantity
        return active_bookings < self.available_quantity

class Booking(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    car_id = db.Column(db.Integer, db.ForeignKey('car.id'), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), default='pending', nullable=False)  # pending, confirmed, cancelled
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    payment = db.relationship('Payment', backref='booking', uselist=False)
    
    def __repr__(self):
        return f'<Booking {self.id} for Car {self.car_id}>'
    
    def calculate_total_price(self):
        """Calculate total price for the booking"""
        # Calculate number of days
        delta = (self.end_date - self.start_date).days
        if delta < 1:
            delta = 1  # Minimum 1 day
        
        # Get price per day from associated car
        price_per_day = self.car.price_per_day
        
        return price_per_day * delta

class Payment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey('booking.id'), nullable=False)
    payment_status = db.Column(db.String(20), default='pending', nullable=False)  # pending, paid, failed
    amount = db.Column(db.Float, nullable=False)
    transaction_date = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<Payment {self.id} for Booking {self.booking_id}>'
