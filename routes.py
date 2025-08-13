from flask import render_template, redirect, url_for, flash, request, abort
from flask_login import login_user, logout_user, current_user, login_required
from urllib.parse import urlparse
from app import app, db
from models import User, Car, Booking, Payment
from forms import (RegistrationForm, LoginForm, CarForm, BookingForm, 
                  BookingStatusForm, PaymentForm, CarSearchForm)
from datetime import datetime, timedelta
from functools import wraps

# Custom decorator for admin access
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin():
            flash('Admin access required', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

# Home page
@app.route('/')
def index():
    # Get featured cars (limited to 4)
    featured_cars = Car.query.filter(Car.available_quantity > 0).limit(4).all()
    return render_template('index.html', featured_cars=featured_cars)

# User authentication routes
@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    form = RegistrationForm()
    if form.validate_on_submit():
        user = User(username=form.username.data, email=form.email.data)
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        flash('Your account has been created! You can now log in.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html', title='Register', form=form)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user is None or not user.check_password(form.password.data):
            flash('Invalid email or password', 'danger')
            return redirect(url_for('login'))
        
        login_user(user, remember=form.remember.data)
        next_page = request.args.get('next')
        if not next_page or urlparse(next_page).netloc != '':
            if user.is_admin():
                next_page = url_for('admin_dashboard')
            else:
                next_page = url_for('index')
        
        return redirect(next_page)
    
    return render_template('login.html', title='Login', form=form)

@app.route('/logout')
def logout():
    logout_user()
    flash('You have been logged out', 'info')
    return redirect(url_for('index'))

# Car routes
@app.route('/cars', methods=['GET', 'POST'])
def cars():
    form = CarSearchForm()
    
    # Process search filters
    query = Car.query
    
    # Handle both POST and GET parameters
    if request.method == 'POST' and form.validate() or request.args:
        # Get search parameters from either form or request args
        make = form.make.data if form.make.data else request.args.get('make', '')
        model = form.model.data if form.model.data else request.args.get('model', '')
        min_price = form.min_price.data if form.min_price.data else request.args.get('min_price', 0, type=float)
        max_price = form.max_price.data if form.max_price.data else request.args.get('max_price', 0, type=float)
        
        # For GET requests, populate the form with the URL parameters
        if request.method == 'GET' and request.args:
            form.make.data = request.args.get('make', '')
            form.model.data = request.args.get('model', '')
            form.min_price.data = request.args.get('min_price', None, type=float)
            form.max_price.data = request.args.get('max_price', None, type=float)
            
            # Handle dates
            start_date_str = request.args.get('start_date', '')
            end_date_str = request.args.get('end_date', '')
            if start_date_str:
                try:
                    form.start_date.data = datetime.strptime(start_date_str, '%Y-%m-%d').date()
                except ValueError:
                    form.start_date.data = None
            if end_date_str:
                try:
                    form.end_date.data = datetime.strptime(end_date_str, '%Y-%m-%d').date()
                except ValueError:
                    form.end_date.data = None
        
        # Apply filters - improved case-insensitive search
        if make:
            query = query.filter(Car.make.ilike(f'%{make}%'))
        if model:
            query = query.filter(Car.model.ilike(f'%{model}%'))
        if min_price and min_price > 0:
            query = query.filter(Car.price_per_day >= min_price)
        if max_price and max_price > 0:
            query = query.filter(Car.price_per_day <= max_price)
            
        # Get all cars that match the filters
        filtered_cars = query.all()
        
        # Filter by availability dates if provided
        start_date = form.start_date.data if hasattr(form, 'start_date') and form.start_date.data else None
        end_date = form.end_date.data if hasattr(form, 'end_date') and form.end_date.data else None
        
        if start_date and end_date:
            # Filter for availability on Python side
            cars = [car for car in filtered_cars if car.is_available(start_date, end_date)]
        else:
            cars = filtered_cars
    else:
        # If no search is performed, show all cars
        cars = query.all()
    
    return render_template('cars.html', title='Cars', cars=cars, form=form)

@app.route('/car/<int:car_id>')
def car_detail(car_id):
    car = Car.query.get_or_404(car_id)
    booking_form = BookingForm()
    booking_form.car_id.data = car.id
    
    # Default dates for booking (today and tomorrow)
    today = datetime.now().date()
    tomorrow = today + timedelta(days=1)
    booking_form.start_date.data = today
    booking_form.end_date.data = tomorrow
    
    return render_template('car_detail.html', title=f'{car.make} {car.model}', car=car, form=booking_form)

# Booking routes
@app.route('/book', methods=['POST'])
@login_required
def book_car():
    form = BookingForm()
    
    if form.validate_on_submit():
        car_id = form.car_id.data
        start_date = form.start_date.data
        end_date = form.end_date.data
        
        car = Car.query.get_or_404(car_id)
        
        # Check if car is available for the selected dates
        if not car.is_available(start_date, end_date):
            flash('This car is not available for the selected dates', 'danger')
            return redirect(url_for('car_detail', car_id=car_id))
        
        # Create new booking
        booking = Booking(
            user_id=current_user.id,
            car_id=car_id,
            start_date=start_date,
            end_date=end_date,
            status='pending'
        )
        
        db.session.add(booking)
        db.session.commit()
        
        # Calculate total amount
        total_amount = booking.calculate_total_price()
        
        # Create pending payment
        payment = Payment(
            booking_id=booking.id,
            payment_status='pending',
            amount=total_amount
        )
        
        db.session.add(payment)
        db.session.commit()
        
        flash('Your booking has been created. Please await confirmation.', 'success')
        return redirect(url_for('user_bookings'))
    
    # If form validation fails
    for field, errors in form.errors.items():
        for error in errors:
            flash(f"{field}: {error}", 'danger')
    
    return redirect(url_for('cars'))

@app.route('/bookings')
@login_required
def user_bookings():
    bookings = Booking.query.filter_by(user_id=current_user.id).order_by(Booking.created_at.desc()).all()
    return render_template('user_bookings.html', title='My Bookings', bookings=bookings)

@app.route('/cancel_booking/<int:booking_id>', methods=['POST'])
@login_required
def cancel_booking(booking_id):
    booking = Booking.query.get_or_404(booking_id)
    
    # Ensure user owns this booking or is admin
    if booking.user_id != current_user.id and not current_user.is_admin():
        abort(403)
    
    # Only allow cancellation of pending bookings
    if booking.status != 'pending':
        flash('Only pending bookings can be cancelled', 'danger')
        return redirect(url_for('user_bookings'))
    
    booking.status = 'cancelled'
    db.session.commit()
    
    flash('Booking cancelled successfully', 'success')
    
    # Redirect based on user type
    if current_user.is_admin():
        return redirect(url_for('admin_manage_bookings'))
    else:
        return redirect(url_for('user_bookings'))

# Admin routes
@app.route('/admin')
@login_required
@admin_required
def admin_dashboard():
    # Get statistics for dashboard
    total_cars = Car.query.count()
    total_bookings = Booking.query.count()
    active_bookings = Booking.query.filter(Booking.status != 'cancelled').count()
    pending_bookings = Booking.query.filter_by(status='pending').count()
    total_users = User.query.filter_by(role='user').count()
    
    # Get latest bookings
    latest_bookings = Booking.query.order_by(Booking.created_at.desc()).limit(5).all()
    
    stats = {
        'total_cars': total_cars,
        'total_bookings': total_bookings,
        'active_bookings': active_bookings,
        'pending_bookings': pending_bookings,
        'total_users': total_users
    }
    
    return render_template('admin/dashboard.html', title='Admin Dashboard', 
                           stats=stats, latest_bookings=latest_bookings)

@app.route('/admin/cars')
@login_required
@admin_required
def admin_manage_cars():
    cars = Car.query.all()
    return render_template('admin/manage_cars.html', title='Manage Cars', cars=cars)

@app.route('/admin/car/add', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_add_car():
    form = CarForm()
    
    if form.validate_on_submit():
        car = Car(
            make=form.make.data,
            model=form.model.data,
            year=form.year.data,
            price_per_day=form.price_per_day.data,
            available_quantity=form.available_quantity.data,
            description=form.description.data,
            image_url=form.image_url.data
        )
        
        db.session.add(car)
        db.session.commit()
        
        flash('Car added successfully', 'success')
        return redirect(url_for('admin_manage_cars'))
    
    return render_template('admin/add_car.html', title='Add Car', form=form)

@app.route('/admin/car/edit/<int:car_id>', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_edit_car(car_id):
    car = Car.query.get_or_404(car_id)
    form = CarForm(obj=car)
    
    if form.validate_on_submit():
        car.make = form.make.data
        car.model = form.model.data
        car.year = form.year.data
        car.price_per_day = form.price_per_day.data
        car.available_quantity = form.available_quantity.data
        car.description = form.description.data
        car.image_url = form.image_url.data
        
        db.session.commit()
        
        flash('Car updated successfully', 'success')
        return redirect(url_for('admin_manage_cars'))
    
    return render_template('admin/edit_car.html', title='Edit Car', form=form, car=car)

@app.route('/admin/car/delete/<int:car_id>', methods=['POST'])
@login_required
@admin_required
def admin_delete_car(car_id):
    car = Car.query.get_or_404(car_id)
    
    # Check if car has any bookings
    if car.bookings.count() > 0:
        flash('Cannot delete car with existing bookings', 'danger')
        return redirect(url_for('admin_manage_cars'))
    
    db.session.delete(car)
    db.session.commit()
    
    flash('Car deleted successfully', 'success')
    return redirect(url_for('admin_manage_cars'))

@app.route('/admin/bookings')
@login_required
@admin_required
def admin_manage_bookings():
    bookings = Booking.query.order_by(Booking.created_at.desc()).all()
    return render_template('admin/manage_bookings.html', title='Manage Bookings', bookings=bookings)

@app.route('/admin/booking/<int:booking_id>', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_update_booking(booking_id):
    booking = Booking.query.get_or_404(booking_id)
    form = BookingStatusForm(obj=booking)
    payment_form = PaymentForm()
    
    if form.validate_on_submit():
        booking.status = form.status.data
        db.session.commit()
        flash('Booking status updated', 'success')
        return redirect(url_for('admin_manage_bookings'))
    
    if 'payment_submit' in request.form and payment_form.validate_on_submit():
        payment = booking.payment
        if payment:
            payment.payment_status = payment_form.payment_status.data
            db.session.commit()
            flash('Payment status updated', 'success')
        else:
            flash('No payment record found for this booking', 'danger')
        return redirect(url_for('admin_manage_bookings'))
    
    # Pre-fill payment form
    if booking.payment:
        payment_form.booking_id.data = booking.id
        payment_form.amount.data = booking.payment.amount
        payment_form.payment_status.data = booking.payment.payment_status
    
    return render_template('admin/booking_detail.html', title='Update Booking',
                           booking=booking, form=form, payment_form=payment_form)

# Error handlers
@app.errorhandler(404)
def not_found_error(error):
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return render_template('500.html'), 500
