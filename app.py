from flask import Flask, render_template, redirect, url_for, request, session, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
import os
import uuid
import secrets
import string

app = Flask(__name__)
app.secret_key = 'your_secret_key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///blognest.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# File upload configuration
app.config['UPLOAD_FOLDER'] = 'static/uploads/images'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

db = SQLAlchemy(app)

# ------------------ HELPER FUNCTIONS ------------------
def allowed_file(filename):
    """Check if the uploaded file has an allowed extension"""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def save_uploaded_file(file):
    """Save uploaded file with a unique name and return the filename"""
    if file and allowed_file(file.filename):
        # Create unique filename to avoid conflicts
        filename = secure_filename(file.filename)
        name, ext = os.path.splitext(filename)
        unique_filename = f"{name}_{uuid.uuid4().hex[:8]}{ext}"
        
        # Ensure upload directory exists
        os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
        
        # Save file
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
        file.save(file_path)
        
        return unique_filename
    return None

# ------------------ MODELS ------------------
class User(db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)  # Admin role flag
    reset_token = db.Column(db.String(100), nullable=True)
    reset_token_expiry = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationship with posts
    posts = db.relationship('Post', backref='user_author', lazy=True, cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<User {self.username}>'

class Post(db.Model):
    __tablename__ = 'posts'
    
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    author = db.Column(db.String(100), nullable=False, default='Anonymous')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Foreign key to users (optional - can be null for anonymous posts)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    
    # Additional fields for a blog
    slug = db.Column(db.String(200), unique=True, nullable=True)
    published = db.Column(db.Boolean, default=True)
    tags = db.Column(db.String(500), nullable=True)  # Comma-separated tags
    
    # Image fields
    image_filename = db.Column(db.String(255), nullable=True)  # Original filename
    image_path = db.Column(db.String(500), nullable=True)      # Path to saved image
    
    # Relationship with comments
    comments = db.relationship('Comment', backref='post', lazy=True, cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<Post {self.title}>'

class Comment(db.Model):
    __tablename__ = 'comments'
    
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Foreign keys
    post_id = db.Column(db.Integer, db.ForeignKey('posts.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    # Relationship with user
    user = db.relationship('User', backref=db.backref('comments', lazy=True, cascade='all, delete-orphan'))
    
    def __repr__(self):
        return f'<Comment {self.id}>'
    
    def to_dict(self):
        return {
            'id': self.id,
            'content': self.content,
            'author': self.user.username if self.user else 'Anonymous',
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
            'post_id': self.post_id,
            'user_id': self.user_id
        }

# Like system model
class PostLike(db.Model):
    __tablename__ = 'post_likes'
    
    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey('posts.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Ensure a user can only like a post once
    __table_args__ = (db.UniqueConstraint('post_id', 'user_id', name='unique_post_like'),)
    
    # Relationships
    post = db.relationship('Post', backref=db.backref('likes', lazy=True, cascade='all, delete-orphan'))
    user = db.relationship('User', backref=db.backref('liked_posts', lazy=True, cascade='all, delete-orphan'))
    
    def __repr__(self):
        return f'<PostLike {self.user_id}:{self.post_id}>'

# ------------------ ROUTES ------------------

# HOME ROUTE
@app.route('/')
def home():
    posts = Post.query.order_by(Post.created_at.desc()).all()
    
    # Get user's liked posts if logged in
    user_liked_posts = set()
    if 'user_id' in session:
        user_likes = PostLike.query.filter_by(user_id=session['user_id']).all()
        user_liked_posts = {like.post_id for like in user_likes}
    
    return render_template('index.html', posts=posts, user_liked_posts=user_liked_posts)

# DASHBOARD
@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        flash("Please login first!", "warning")
        return redirect(url_for('login'))
    posts = Post.query.filter_by(user_id=session['user_id']).order_by(Post.created_at.desc()).all()
    return render_template('dashboard.html', posts=posts)

# LOGIN
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password_hash, password):
            session['user_id'] = user.id
            session['name'] = user.username
            session['is_admin'] = user.is_admin
            flash("Logged in successfully!", "success")
            if user.is_admin:
                return redirect(url_for('admin_dashboard'))
            return redirect(url_for('dashboard'))
        else:
            flash("Invalid email or password!", "danger")
    return render_template('login.html')

# ADMIN LOGIN
@app.route('/admin', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        # Hardcoded admin credentials
        admin_email = "admin@blognest.com"
        admin_password = "admin123"
        
        if email == admin_email and password == admin_password:
            # Check if admin user exists
            admin = User.query.filter_by(email=admin_email).first()
            if not admin:
                # Create admin user if it doesn't exist
                password_hash = generate_password_hash(admin_password)
                admin = User(username="Admin", email=admin_email, password_hash=password_hash, is_admin=True)
                db.session.add(admin)
                db.session.commit()
            
            session['user_id'] = admin.id
            session['name'] = admin.username
            session['is_admin'] = True
            flash("Logged in as administrator!", "success")
            return redirect(url_for('admin_dashboard'))
        else:
            flash("Invalid admin credentials!", "danger")
    return render_template('admin_login.html')

# ADMIN DASHBOARD
@app.route('/admin/dashboard')
def admin_dashboard():
    if 'user_id' not in session or not session.get('is_admin', False):
        flash("Admin access required!", "danger")
        return redirect(url_for('admin_login'))
    
    posts = Post.query.order_by(Post.created_at.desc()).all()
    return render_template('admin_dashboard.html', posts=posts)

# ADMIN DELETE POST
@app.route('/admin/delete/<int:post_id>', methods=['GET'])
def admin_delete_post(post_id):
    if 'user_id' not in session or not session.get('is_admin', False):
        flash("Admin access required!", "danger")
        return redirect(url_for('admin_login'))
    
    post = Post.query.get_or_404(post_id)
    db.session.delete(post)
    db.session.commit()
    flash("Post deleted successfully!", "success")
    return redirect(url_for('admin_dashboard'))

# ADMIN DELETE COMMENT
@app.route('/admin/delete_comment/<int:comment_id>', methods=['GET'])
def admin_delete_comment(comment_id):
    if 'user_id' not in session or not session.get('is_admin', False):
        flash("Admin access required!", "danger")
        return redirect(url_for('admin_login'))
    
    comment = Comment.query.get_or_404(comment_id)
    post_id = comment.post_id  # Store post_id before deleting the comment
    db.session.delete(comment)
    db.session.commit()
    flash("Comment deleted successfully!", "success")
    return redirect(url_for('view_post', post_id=post_id))

# SIGNUP
@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form['name']  # assuming form field is 'name'
        email = request.form['email']
        password = request.form['password']
        
        # Check if email already exists
        existing_email = User.query.filter_by(email=email).first()
        if existing_email:
            flash("Email already exists! Please use a different email.", "warning")
            return redirect(url_for('signup'))
            
        # Check if username already exists
        existing_username = User.query.filter_by(username=username).first()
        if existing_username:
            flash("Username already exists! Please choose a different username.", "warning")
            return redirect(url_for('signup'))
        
        try:
            password_hash = generate_password_hash(password)
            new_user = User(username=username, email=email, password_hash=password_hash)
            db.session.add(new_user)
            db.session.commit()
            flash("Account created successfully! Please login.", "success")
            return redirect(url_for('login'))
        except Exception as e:
            db.session.rollback()
            flash("An error occurred while creating your account. Please try again.", "danger")
            print(f"Signup error: {e}")  # For debugging
            return redirect(url_for('signup'))
    return render_template('signup.html')

# PROFILE
@app.route('/profile')
def profile():
    if 'user_id' not in session:
        flash("Please login first!", "warning")
        return redirect(url_for('login'))
    
    user = User.query.get_or_404(session['user_id'])
    posts = Post.query.filter_by(user_id=session['user_id']).order_by(Post.created_at.desc()).all()
    
    # Calculate user statistics
    total_posts = len(posts)
    total_words = sum(len(post.content.split()) if post.content else 0 for post in posts)
    total_likes = sum(len(post.likes) for post in posts)
    total_comments = sum(len(post.comments) for post in posts)
    
    # Get most popular post
    most_liked_post = max(posts, key=lambda p: len(p.likes)) if posts else None
    
    # Get recent activity (last 5 posts)
    recent_posts = posts[:5]
    
    # Calculate join date
    join_date = user.created_at if hasattr(user, 'created_at') else None
    
    user_stats = {
        'total_posts': total_posts,
        'total_words': total_words,
        'total_likes': total_likes,
        'total_comments': total_comments,
        'most_liked_post': most_liked_post,
        'join_date': join_date
    }
    
    return render_template('profile.html', user=user, posts=posts, recent_posts=recent_posts, stats=user_stats)

# LOGOUT
@app.route('/logout')
def logout():
    session.clear()
    flash("Logged out successfully!", "info")
    return redirect(url_for('home'))

# PASSWORD RESET REQUEST
@app.route('/reset_password', methods=['GET', 'POST'])
def reset_request():
    if 'user_id' in session:
        return redirect(url_for('home'))
    
    if request.method == 'POST':
        email = request.form.get('email')
        user = User.query.filter_by(email=email).first()
        
        if user:
            # Generate token
            token = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(32))
            user.reset_token = token
            user.reset_token_expiry = datetime.utcnow() + timedelta(hours=1)
            db.session.commit()
            
            # In a real application, you would send an email here
            reset_url = url_for('reset_token', token=token, _external=True)
            
            # For demo purposes, create a clickable link and redirect directly
            flash(f'<a href="{reset_url}" class="alert-link">Click here to reset your password</a>', "info")
            
            # Automatically redirect to the reset page
            return redirect(url_for('reset_token', token=token))
        else:
            flash("No account found with that email.", "warning")
    
    return render_template('reset_request.html')

# PASSWORD RESET WITH TOKEN
@app.route('/reset_password/<token>', methods=['GET', 'POST'])
def reset_token(token):
    if 'user_id' in session:
        return redirect(url_for('home'))
    
    user = User.query.filter_by(reset_token=token).first()
    
    if not user or not user.reset_token_expiry or user.reset_token_expiry < datetime.utcnow():
        flash("Invalid or expired token. Please request a new password reset.", "warning")
        return redirect(url_for('reset_request'))
    
    if request.method == 'POST':
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        if not password or len(password) < 6:
            flash("Password must be at least 6 characters long.", "danger")
            return render_template('reset_token.html', token=token)
        
        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template('reset_token.html', token=token)
        
        # Update password
        user.password_hash = generate_password_hash(password)
        user.reset_token = None
        user.reset_token_expiry = None
        db.session.commit()
        
        flash("Your password has been updated! You can now log in with your new password.", "success")
        return redirect(url_for('login'))
    
    return render_template('reset_token.html', token=token)


# CREATE POST
@app.route('/create', methods=['GET', 'POST'])
def create():
    if 'user_id' not in session:
        flash("Please login first!", "warning")
        return redirect(url_for('login'))
    if request.method == 'POST':
        # DEBUG: Print form data
        print("🔍 DEBUG: Form data received:")
        print(f"  All form keys: {list(request.form.keys())}")
        print(f"  All form values: {dict(request.form)}")
        
        title = request.form.get('title', '').strip()
        content = request.form.get('content', '').strip()
        tags = request.form.get('tags', '').strip()
        
        print(f"  Title: '{title}' (length: {len(title)})")
        print(f"  Content: '{content[:50]}...' (length: {len(content)})")
        print(f"  Tags: '{tags}'")
        print(f"  Session user_id: {session.get('user_id')}")
        print(f"  Session name: {session.get('name')}")
        
        # Check if title or content is empty
        if not title:
            print("⚠️ WARNING: Title is empty!")
            flash("Title cannot be empty!", "danger")
            return redirect(url_for('create'))
        
        if not content:
            print("⚠️ WARNING: Content is empty!")
            flash("Content cannot be empty!", "danger")  
            return redirect(url_for('create'))
        
        # Handle image upload
        image_filename = None
        image_path = None
        
        if 'image' in request.files:
            file = request.files['image']
            if file.filename != '':
                saved_filename = save_uploaded_file(file)
                if saved_filename:
                    image_filename = file.filename  # Original filename
                    image_path = f"uploads/images/{saved_filename}"  # Path relative to static folder
                    flash("Image uploaded successfully!", "success")
                else:
                    flash("Invalid image file. Please use PNG, JPG, JPEG, GIF, or WEBP.", "warning")
        
        new_post = Post(title=title, content=content, author=session['name'],
                        user_id=session['user_id'], tags=tags,
                        image_filename=image_filename, image_path=image_path)
        db.session.add(new_post)
        db.session.commit()
        flash("Post created successfully!", "success")
        return redirect(url_for('dashboard'))
    return render_template('create.html')

# VIEW SINGLE POST
@app.route('/post/<int:post_id>')
def view_post(post_id):
    post = Post.query.get_or_404(post_id)
    
    # Get comments ordered by creation date
    comments = Comment.query.filter_by(post_id=post_id).order_by(Comment.created_at.desc()).all()
    
    # Get like information
    like_count = PostLike.query.filter_by(post_id=post_id).count()
    user_liked = False
    
    if 'user_id' in session:
        user_liked = PostLike.query.filter_by(post_id=post_id, user_id=session['user_id']).first() is not None
    
    return render_template('post_detail.html', 
                         post=post, 
                         comments=comments,
                         like_count=like_count,
                         user_liked=user_liked)

# EDIT POST
@app.route('/edit/<int:post_id>', methods=['GET', 'POST'])
def edit(post_id):
    post = Post.query.get_or_404(post_id)
    if 'user_id' not in session or session['user_id'] != post.user_id:
        flash("Unauthorized access!", "danger")
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        post.title = request.form['title']
        post.content = request.form['content']
        post.tags = request.form.get('tags')
        
        # Handle image upload
        if 'image' in request.files:
            file = request.files['image']
            if file.filename != '':
                saved_filename = save_uploaded_file(file)
                if saved_filename:
                    # Remove old image if it exists
                    if post.image_path:
                        old_image_path = os.path.join('static', post.image_path)
                        if os.path.exists(old_image_path):
                            os.remove(old_image_path)
                    
                    post.image_filename = file.filename
                    post.image_path = f"uploads/images/{saved_filename}"
                    flash("Image updated successfully!", "success")
                else:
                    flash("Invalid image file. Please use PNG, JPG, JPEG, GIF, or WEBP.", "warning")
        
        db.session.commit()
        flash("Post updated successfully!", "success")
        return redirect(url_for('dashboard'))
    return render_template('edit.html', post=post)

# DELETE POST
@app.route('/delete/<int:post_id>', methods=['GET', 'DELETE'])
def delete(post_id):
    post = Post.query.get_or_404(post_id)
    if 'user_id' not in session or session['user_id'] != post.user_id:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({'success': False, 'message': 'Unauthorized access'}), 403
        flash("Unauthorized access!", "danger")
        return redirect(url_for('dashboard'))
    
    try:
        # Remove associated image file if exists
        if post.image_path:
            old_image_path = os.path.join('static', post.image_path)
            if os.path.exists(old_image_path):
                os.remove(old_image_path)
        
        db.session.delete(post)
        db.session.commit()
        
        # Handle AJAX requests
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({
                'success': True, 
                'message': 'Post deleted successfully',
                'redirect_url': url_for('profile') if request.referrer and 'profile' in request.referrer else url_for('dashboard')
            })
        
        flash("Post deleted successfully!", "success")
        return redirect(url_for('profile') if request.referrer and 'profile' in request.referrer else url_for('dashboard'))
        
    except Exception as e:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({'success': False, 'message': 'Failed to delete post'}), 500
        flash("Failed to delete post. Please try again.", "danger")
        return redirect(url_for('profile') if request.referrer and 'profile' in request.referrer else url_for('dashboard'))


# ------------------ COMMENT ROUTES ------------------

@app.route('/post/<int:post_id>/comment', methods=['POST'])
def add_comment(post_id):
    """Add a new comment to a post (AJAX and regular form)"""
    if 'user_id' not in session:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.is_json:
            return jsonify({'success': False, 'message': 'Not logged in'}), 403
        flash("Please login to comment!", "warning")
        return redirect(url_for('login'))
    
    post = Post.query.get_or_404(post_id)
    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    
    if request.is_json:
        content = request.json.get('content', '').strip()
    else:
        content = request.form.get('comment', '').strip()  # Match form field name
    
    if not content:
        if is_ajax:
            return jsonify({'success': False, 'message': 'Comment cannot be empty'}), 400
        flash("Comment cannot be empty!", "error")
        return redirect(url_for('view_post', post_id=post_id))
    
    user = User.query.get(session['user_id'])
    comment = Comment(
        content=content,
        post_id=post_id,
        user_id=session['user_id']
    )
    
    db.session.add(comment)
    db.session.commit()
    
    if is_ajax:
        return jsonify({
            'success': True,
            'comment': {
                'id': comment.id,
                'content': comment.content,
                'author_name': user.username,
                'created_at': comment.created_at.strftime('%B %d, %Y at %I:%M %p'),
                'user_id': comment.user_id,
                'can_edit': True
            },
            'comments_count': len(post.comments)
        })
    
    flash("Comment added successfully!", "success")
    return redirect(url_for('view_post', post_id=post_id) + '#comments')

@app.route('/comment/<int:comment_id>/edit', methods=['POST'])
def edit_comment(comment_id):
    """Edit a comment"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Not logged in'}), 403
    
    comment = Comment.query.get_or_404(comment_id)
    
    if comment.user_id != session['user_id']:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 403
    
    content = request.json.get('content', '').strip()
    if not content:
        return jsonify({'success': False, 'message': 'Comment cannot be empty'}), 400
    
    comment.content = content
    db.session.commit()
    
    return jsonify({
        'success': True, 
        'message': 'Comment updated successfully',
        'comment': {
            'id': comment.id,
            'content': comment.content,
            'updated_at': comment.created_at.strftime('%B %d, %Y at %I:%M %p')
        }
    })

@app.route('/comment/<int:comment_id>/delete', methods=['DELETE', 'POST'])
def delete_comment(comment_id):
    """Delete a comment"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Not logged in'}), 403
    
    comment = Comment.query.get_or_404(comment_id)
    
    if comment.user_id != session['user_id']:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 403
    
    db.session.delete(comment)
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Comment deleted successfully'})

# ------------------ LIKE SYSTEM ROUTES ------------------

@app.route('/post/<int:post_id>/like', methods=['POST'])
def toggle_like(post_id):
    """Toggle like/unlike for a post"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Not logged in'}), 403
    
    post = Post.query.get_or_404(post_id)
    user_id = session['user_id']
    
    # Check if user already liked this post
    existing_like = PostLike.query.filter_by(post_id=post_id, user_id=user_id).first()
    
    if existing_like:
        # Unlike the post
        db.session.delete(existing_like)
        liked = False
    else:
        # Like the post
        new_like = PostLike(post_id=post_id, user_id=user_id)
        db.session.add(new_like)
        liked = True
    
    db.session.commit()
    
    # Get updated like count
    like_count = PostLike.query.filter_by(post_id=post_id).count()
    
    return jsonify({
        'success': True,
        'liked': liked,
        'like_count': like_count,
        'message': 'Like updated successfully'
    })

@app.route('/post/<int:post_id>/share')
def share_post(post_id):
    """Get sharing information for a post"""
    post = Post.query.get_or_404(post_id)
    
    share_data = {
        'title': post.title,
        'description': post.content[:200] + '...' if len(post.content) > 200 else post.content,
        'url': request.host_url + f'post/{post_id}',
        'author': post.author
    }
    
    return share_data

# ERROR HANDLERS
@app.errorhandler(404)
def not_found_error(error):
    """Handle 404 errors"""
    flash("The page you're looking for doesn't exist.", "warning")
    return redirect(url_for('home'))

@app.errorhandler(500)
def internal_error(error):
    """Handle 500 errors"""
    db.session.rollback()
    flash("An internal error occurred. Please try again.", "danger")
    return redirect(url_for('home'))

# AJAX ROUTE FOR PROFILE OPERATIONS
@app.route('/profile/update-bookmarks', methods=['POST'])
def update_bookmarks():
    """Update bookmarks count via AJAX"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Not logged in'}), 403
    
    # This would typically update real bookmark data
    # For now, just return success for client-side simulation
    return jsonify({'success': True, 'message': 'Bookmarks updated'})



# DEBUG PROFILE ROUTE
@app.route('/debug_profile')
def debug_profile():
    """Debug profile route to identify errors"""
    print("🔍 DEBUG: Profile route accessed")
    
    try:
        if 'user_id' not in session:
            return "<h1>Error: Not logged in</h1><p><a href='/login'>Login</a></p>"
        
        print(f"  Session user_id: {session.get('user_id')}")
        print(f"  Session name: {session.get('name')}")
        
        # Test user query
        user = User.query.get(session['user_id'])
        if not user:
            return f"<h1>Error: User not found for ID {session['user_id']}</h1>"
        
        print(f"  User found: {user.username}")
        
        # Test posts query
        posts = Post.query.filter_by(user_id=session['user_id']).all()
        print(f"  User posts: {len(posts)}")
        
        # Test stats calculation
        total_posts = len(posts)
        print(f"  Total posts: {total_posts}")
        
        # Test each stat calculation
        try:
            total_words = sum(len(post.content.split()) if post.content else 0 for post in posts)
            print(f"  Total words: {total_words}")
        except Exception as e:
            print(f"  ❌ Error calculating words: {e}")
            total_words = 0
        
        try:
            total_likes = sum(len(post.likes) for post in posts)
            print(f"  Total likes: {total_likes}")
        except Exception as e:
            print(f"  ❌ Error calculating likes: {e}")
            total_likes = 0
            
        try:
            total_comments = sum(len(post.comments) for post in posts)
            print(f"  Total comments: {total_comments}")
        except Exception as e:
            print(f"  ❌ Error calculating comments: {e}")
            total_comments = 0
        
        # Test most liked post
        try:
            most_liked_post = max(posts, key=lambda p: len(p.likes)) if posts else None
            print(f"  Most liked post: {most_liked_post.title if most_liked_post else 'None'}")
        except Exception as e:
            print(f"  ❌ Error finding most liked post: {e}")
            most_liked_post = None
        
        return f"""
        <html>
        <body style="font-family: Arial; padding: 20px;">
            <h1>Profile Debug Results</h1>
            <div style="background: #e9f7ef; padding: 15px; border-radius: 8px;">
                <h3>✅ All checks passed!</h3>
                <p><strong>User:</strong> {user.username}</p>
                <p><strong>Posts:</strong> {total_posts}</p>
                <p><strong>Words:</strong> {total_words}</p>
                <p><strong>Likes:</strong> {total_likes}</p>
                <p><strong>Comments:</strong> {total_comments}</p>
                <p><strong>Most liked post:</strong> {most_liked_post.title if most_liked_post else 'None'}</p>
            </div>
            <hr>
            <p><a href="/profile">Try Profile Page</a></p>
            <p><a href="/">Back to Home</a></p>
        </body>
        </html>
        """
        
    except Exception as e:
        print(f"❌ Profile debug error: {e}")
        import traceback
        traceback.print_exc()
        
        return f"""
        <html>
        <body style="font-family: Arial; padding: 20px;">
            <h1>Profile Debug Error</h1>
            <div style="background: #f8d7da; color: #721c24; padding: 15px; border-radius: 8px;">
                <h3>❌ Error found:</h3>
                <p><strong>Error:</strong> {str(e)}</p>
                <p><strong>Type:</strong> {type(e).__name__}</p>
            </div>
            <hr>
            <p><a href="/login">Login</a></p>
            <p><a href="/">Back to Home</a></p>
        </body>
        </html>
        """

# TEST ROUTE - Simple form test
@app.route('/test_form', methods=['GET', 'POST'])
def test_form():
    """Simple test form to debug submission issues"""
    print(f"🔍 TEST FORM ACCESSED - Method: {request.method}")
    
    if request.method == 'POST':
        print("🔍 POST REQUEST RECEIVED!")
        print(f"  Request form exists: {hasattr(request, 'form')}")
        print(f"  Form keys: {list(request.form.keys()) if hasattr(request, 'form') else 'NO FORM'}")
        print(f"  Form data: {dict(request.form) if hasattr(request, 'form') else 'NO FORM'}")
        
        try:
            title = request.form.get('title', 'NOT_FOUND').strip()
            content = request.form.get('content', 'NOT_FOUND').strip()
            
            print(f"  Title: '{title}' (length: {len(title)})")
            print(f"  Content: '{content}' (length: {len(content)})")
            
            message = f"Form received! Title: '{title}', Content: '{content[:30]}...'"
            return f"""
            <html>
            <body style="font-family: Arial; padding: 40px;">
                <h1>Form Submission Result</h1>
                <div style="background: #d4edda; color: #155724; padding: 15px; border-radius: 5px;">
                    {message}
                </div>
                <p><a href="/test_form">Try Again</a></p>
                <p><a href="/">Back to Home</a></p>
            </body>
            </html>
            """
            
        except Exception as e:
            print(f"❌ Error processing form: {e}")
            return f"<h1>Error: {e}</h1><a href='/test_form'>Try Again</a>"
    
    # GET request - show form
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Test Form</title>
        <style>
            body { font-family: Arial, sans-serif; margin: 40px; }
            .form-group { margin: 20px 0; }
            input, textarea { width: 300px; padding: 10px; margin: 5px 0; display: block; }
            button { background: #007bff; color: white; padding: 10px 20px; border: none; border-radius: 5px; cursor: pointer; }
        </style>
    </head>
    <body>
        <h1>Simple Form Test</h1>
        <p><strong>Instructions:</strong> Fill both fields and click submit.</p>
        
        <form method="POST" action="/test_form">
            <div class="form-group">
                <label>Title:</label>
                <input type="text" name="title" placeholder="Enter a title" required>
            </div>
            
            <div class="form-group">
                <label>Content:</label>
                <textarea name="content" rows="3" placeholder="Enter some content" required></textarea>
            </div>
            
            <button type="submit">Submit Test</button>
        </form>
        
        <hr>
        <p><a href="/">← Back to Home</a> | <a href="/create">← Back to Create</a></p>
    </body>
    </html>
    """
def test_form():
    """Simple test form to debug submission issues"""
    if request.method == 'POST':
        print("🔍 TEST FORM DEBUG:")
        print(f"  Form keys: {list(request.form.keys())}")
        print(f"  Form data: {dict(request.form)}")
        print(f"  Title: '{request.form.get('title', 'MISSING')}'")
        print(f"  Content: '{request.form.get('content', 'MISSING')}'")
        
        title = request.form.get('title', '').strip()
        content = request.form.get('content', '').strip()
        
        if title and content:
            flash(f"SUCCESS: Title='{title}', Content='{content[:50]}...'", "success")
        else:
            flash(f"ERROR: Title='{title}' Content='{content}'", "danger")
        
        return redirect(url_for('test_form'))
    
    # Simple HTML form
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Test Form</title>
        <style>
            body { font-family: Arial, sans-serif; margin: 40px; }
            .form-group { margin: 20px 0; }
            input, textarea { width: 100%; padding: 10px; margin: 5px 0; }
            button { background: #007bff; color: white; padding: 10px 20px; border: none; border-radius: 5px; cursor: pointer; }
            .alert { padding: 15px; margin: 10px 0; border-radius: 5px; }
            .success { background: #d4edda; color: #155724; }
            .danger { background: #f8d7da; color: #721c24; }
        </style>
    </head>
    <body>
        <h1>Test Form Submission</h1>
        <p>This is a simple test to check if form submission works.</p>
        
        """ + """
        {% with messages = get_flashed_messages(with_categories=true) %}
          {% if messages %}
            {% for category, message in messages %}
              <div class="alert {{ category }}">{{ message }}</div>
            {% endfor %}
          {% endif %}
        {% endwith %}
        """ + """
        
        <form method="POST">
            <div class="form-group">
                <label>Title:</label>
                <input type="text" name="title" placeholder="Enter title" required>
            </div>
            
            <div class="form-group">
                <label>Content:</label>
                <textarea name="content" rows="5" placeholder="Enter content" required></textarea>
            </div>
            
            <button type="submit">Test Submit</button>
        </form>
        
        <hr>
        <p><a href="/">← Back to Home</a></p>
        <p><a href="/create">← Back to Create</a></p>
    </body>
    </html>
    """

# DEBUG ROUTE for testing posts
@app.route('/debug/posts')
def debug_posts():
    posts = Post.query.order_by(Post.created_at.desc()).all()
    html_output = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Posts Debug</title>
        <style>
            body {{ font-family: Arial, sans-serif; margin: 20px; }}
            .post {{ background: #f0f0f0; margin: 10px 0; padding: 15px; border-radius: 5px; }}
            .title {{ font-size: 20px; font-weight: bold; color: #333; }}
            .content {{ margin: 10px 0; color: #666; }}
        </style>
    </head>
    <body>
        <h1>Posts Debug - Total: {len(posts)}</h1>
    """
    
    for post in posts:
        html_output += f"""
        <div class="post">
            <div class="title">Title: {post.title}</div>
            <div class="content">Content: {post.content[:200]}...</div>
            <div>Author: {post.author}</div>
            <div>Created: {post.created_at}</div>
            <div>Published: {post.published}</div>
        </div>
        """
    
    html_output += "</body></html>"
    return html_output

# RUN SERVER


# DEBUG ROUTE
@app.route('/debug_post')
def debug_post():
    """Debug route to see post data"""
    posts = Post.query.order_by(Post.created_at.desc()).all()
    
    html = f"""
    <html>
    <head><title>Debug Posts</title></head>
    <body style="font-family: monospace; padding: 20px;">
        <h1>Debug Post Data</h1>
        <p>Found {len(posts)} posts:</p>
    """
    
    for i, post in enumerate(posts, 1):
        html += f"""
        <div style="border: 2px solid #ccc; margin: 20px 0; padding: 15px;">
            <h3>Post {i} (ID: {post.id})</h3>
            <p><strong>Title:</strong> "{post.title}" (Length: {len(post.title) if post.title else 0})</p>
            <p><strong>Content:</strong> "{post.content[:100] if post.content else 'EMPTY'}..." (Length: {len(post.content) if post.content else 0})</p>
            <p><strong>Author:</strong> "{post.author}"</p>
            <p><strong>Image:</strong> "{post.image_path}"</p>
            <p><strong>Created:</strong> {post.created_at}</p>
            
            <h4>Template Output Test:</h4>
            <div style="background: #f0f0f0; padding: 10px;">
                <h5>{{ post.title }}</h5> → <h5>{post.title}</h5>
                <p>{{ post.content[:120] }}...</p> → <p>{post.content[:120] if post.content else 'EMPTY'}...</p>
            </div>
        </div>
        """
    
    html += """
        <hr>
        <p><a href="/">← Back to Home Page</a></p>
        <p><strong>Instructions:</strong> Compare this data with what you see on the home page.</p>
    </body>
    </html>
    """
    
    return html

# DIAGNOSTIC ROUTE
@app.route('/diagnostic')
def diagnostic():
    """Simple diagnostic page to check if app is working"""
    import os
    from datetime import datetime
    
    info = {
        'status': 'OK',
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'database_exists': os.path.exists('instance/blognest.db'),
        'templates_exist': os.path.exists('templates/index.html'),
        'css_exists': os.path.exists('static/css/feminine-theme.css'),
        'posts_count': Post.query.count(),
        'users_count': User.query.count(),
    }
    
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>BlogNest Diagnostic</title>
        <style>
            body {{ font-family: Arial, sans-serif; margin: 40px; background: #f5f5f5; }}
            .container {{ background: white; padding: 30px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }}
            .status {{ color: #28a745; font-size: 24px; margin-bottom: 20px; }}
            .info {{ margin: 10px 0; padding: 10px; background: #e9ecef; border-radius: 5px; }}
            .ok {{ color: #28a745; }}
            .error {{ color: #dc3545; }}
            a {{ color: #007bff; text-decoration: none; }}
            a:hover {{ text-decoration: underline; }}
        </style>
    </head>
    <body>
        <div class="container">
            <h1 class="status">🎉 BlogNest Diagnostic - {info['status']}</h1>
            <div class="info"><strong>Timestamp:</strong> {info['timestamp']}</div>
            <div class="info"><strong>Database exists:</strong> <span class="{'ok' if info['database_exists'] else 'error'}">{info['database_exists']}</span></div>
            <div class="info"><strong>Templates exist:</strong> <span class="{'ok' if info['templates_exist'] else 'error'}">{info['templates_exist']}</span></div>
            <div class="info"><strong>CSS exists:</strong> <span class="{'ok' if info['css_exists'] else 'error'}">{info['css_exists']}</span></div>
            <div class="info"><strong>Posts in database:</strong> {info['posts_count']}</div>
            <div class="info"><strong>Users in database:</strong> {info['users_count']}</div>
            <div style="margin-top: 30px;">
                <h3>Navigation Test:</h3>
                <p><a href="/">🏠 Home Page</a></p>
                <p><a href="/login">🔐 Login Page</a></p>  
                <p><a href="/signup">📝 Signup Page</a></p>
                <p><a href="/diagnostic">🔧 Diagnostic Page (this page)</a></p>
            </div>
            <div style="margin-top: 30px; color: #666;">
                <p><strong>If you see this page, your Flask app is working correctly!</strong></p>
                <p>Try clearing your browser cache and refreshing the home page.</p>
            </div>
        </div>
    </body>
    </html>
    """
    
    return html


# CACHE BUSTING - Force browser refresh
@app.after_request
def after_request(response):
    """Add headers to prevent caching"""
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate, public, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    response.headers['Last-Modified'] = datetime.now().strftime('%a, %d %b %Y %H:%M:%S GMT')
    return response

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)
