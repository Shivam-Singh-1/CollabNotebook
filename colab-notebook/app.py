import streamlit as st
import sqlite3
import markdown
import difflib
import time
import hashlib
from datetime import datetime
from typing import Optional, Tuple, List, Dict
import threading
import os

# Configure page
st.set_page_config(
    page_title="Collaborative Markdown Notebook",
    page_icon="📝",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Database setup
DB_FILE = "notebooks.db"

def init_database():
    """Initialize the SQLite database with required tables."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    # Create notebooks table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS notebooks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT DEFAULT '',
            last_modified TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            created_by TEXT DEFAULT 'anonymous',
            version_hash TEXT DEFAULT ''
        )
    """)
    
    # Create edit_history table for tracking changes
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS edit_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            notebook_id INTEGER,
            user_name TEXT,
            content TEXT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            version_hash TEXT,
            FOREIGN KEY (notebook_id) REFERENCES notebooks (id)
        )
    """)
    
    conn.commit()
    conn.close()

def get_content_hash(content: str) -> str:
    """Generate a hash for content versioning."""
    return hashlib.md5(content.encode()).hexdigest()

def create_notebook(title: str, username: str) -> int:
    """Create a new notebook and return its ID."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    initial_content = f"# {title}\n\nWelcome to your collaborative notebook! Start editing below.\n\n## Getting Started\n\n- This notebook supports **Markdown** formatting\n- Changes are saved automatically\n- Multiple users can edit simultaneously\n- Conflicts are resolved with a merge interface\n\nCreated by: {username}"
    content_hash = get_content_hash(initial_content)
    
    cursor.execute("""
        INSERT INTO notebooks (title, content, created_by, version_hash) 
        VALUES (?, ?, ?, ?)
    """, (title, initial_content, username, content_hash))
    
    notebook_id = cursor.lastrowid
    
    # Add to edit history
    cursor.execute("""
        INSERT INTO edit_history (notebook_id, user_name, content, version_hash)
        VALUES (?, ?, ?, ?)
    """, (notebook_id, username, initial_content, content_hash))
    
    conn.commit()
    conn.close()
    return notebook_id

def get_all_notebooks() -> List[Dict]:
    """Get all notebooks with basic info."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, title, last_modified, created_by 
        FROM notebooks 
        ORDER BY last_modified DESC
    """)
    notebooks = []
    for row in cursor.fetchall():
        notebooks.append({
            'id': row[0],
            'title': row[1],
            'last_modified': row[2],
            'created_by': row[3]
        })
    conn.close()
    return notebooks

def get_notebook(notebook_id: int) -> Optional[Dict]:
    """Get a specific notebook by ID."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, title, content, last_modified, created_by, version_hash
        FROM notebooks WHERE id = ?
    """, (notebook_id,))
    
    row = cursor.fetchone()
    conn.close()
    
    if row:
        return {
            'id': row[0],
            'title': row[1],
            'content': row[2],
            'last_modified': row[3],
            'created_by': row[4],
            'version_hash': row[5]
        }
    return None

def update_notebook(notebook_id: int, content: str, username: str, expected_hash: str) -> Tuple[bool, str, str]:
    """
    Update notebook content with conflict detection.
    Returns (success, current_hash, current_content)
    """
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    # Get current version
    cursor.execute("SELECT content, version_hash FROM notebooks WHERE id = ?", (notebook_id,))
    row = cursor.fetchone()
    
    if not row:
        conn.close()
        return False, "", ""
    
    current_content, current_hash = row
    
    # Check for conflicts
    if current_hash != expected_hash:
        conn.close()
        return False, current_hash, current_content
    
    # No conflict, proceed with update
    new_hash = get_content_hash(content)
    cursor.execute("""
        UPDATE notebooks 
        SET content = ?, last_modified = CURRENT_TIMESTAMP, version_hash = ?
        WHERE id = ?
    """, (content, new_hash, notebook_id))
    
    # Add to edit history
    cursor.execute("""
        INSERT INTO edit_history (notebook_id, user_name, content, version_hash)
        VALUES (?, ?, ?, ?)
    """, (notebook_id, username, content, new_hash))
    
    conn.commit()
    conn.close()
    return True, new_hash, content

def get_edit_history(notebook_id: int, limit: int = 10) -> List[Dict]:
    """Get recent edit history for a notebook."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT user_name, timestamp, version_hash
        FROM edit_history 
        WHERE notebook_id = ?
        ORDER BY timestamp DESC
        LIMIT ?
    """, (notebook_id, limit))
    
    history = []
    for row in cursor.fetchall():
        history.append({
            'user': row[0],
            'timestamp': row[1],
            'version_hash': row[2]
        })
    conn.close()
    return history

def create_diff_html(old_content: str, new_content: str) -> str:
    """Create an HTML diff between two content versions."""
    old_lines = old_content.splitlines(keepends=True)
    new_lines = new_content.splitlines(keepends=True)
    
    differ = difflib.HtmlDiff()
    diff_html = differ.make_file(old_lines, new_lines, 
                                fromdesc='Current Server Version', 
                                todesc='Your Local Version',
                                context=True, numlines=3)
    return diff_html

def merge_content(base_content: str, local_content: str, remote_content: str) -> str:
    """Simple three-way merge (basic implementation)."""
    # This is a simplified merge - in production, you'd want more sophisticated merging
    if local_content == remote_content:
        return local_content
    
    # If only one side changed, use that
    if base_content == local_content:
        return remote_content
    if base_content == remote_content:
        return local_content
    
    # Both changed - return a conflict marker version
    return f"""# MERGE CONFLICT - Please resolve manually

## Your Version:
{local_content}

## Server Version:
{remote_content}

## Original:
{base_content}
"""

# Initialize session state
if 'username' not in st.session_state:
    st.session_state.username = ''
if 'current_notebook_id' not in st.session_state:
    st.session_state.current_notebook_id = None
if 'current_content' not in st.session_state:
    st.session_state.current_content = ''
if 'current_hash' not in st.session_state:
    st.session_state.current_hash = ''
if 'last_auto_save' not in st.session_state:
    st.session_state.last_auto_save = 0
if 'conflict_mode' not in st.session_state:
    st.session_state.conflict_mode = False
if 'conflict_data' not in st.session_state:
    st.session_state.conflict_data = {}

# Initialize database
init_database()

# Main UI
st.title("📝 Collaborative Markdown Notebook")

# Sidebar for navigation and user info
with st.sidebar:
    st.header("👤 User")
    username = st.text_input("Username", value=st.session_state.username, 
                           placeholder="Enter your name")
    if username != st.session_state.username:
        st.session_state.username = username
        st.rerun()
    
    if not st.session_state.username:
        st.warning("Please enter a username to continue")
        st.stop()
    
    st.header("📚 Notebooks")
    
    # Create new notebook
    with st.expander("➕ Create New Notebook"):
        new_title = st.text_input("Notebook Title", placeholder="My New Notebook")
        if st.button("Create Notebook") and new_title:
            notebook_id = create_notebook(new_title, st.session_state.username)
            st.session_state.current_notebook_id = notebook_id
            st.success(f"Created notebook: {new_title}")
            st.rerun()
    
    # List existing notebooks
    notebooks = get_all_notebooks()
    for nb in notebooks:
        col1, col2 = st.columns([3, 1])
        with col1:
            if st.button(f"📄 {nb['title']}", key=f"nb_{nb['id']}", 
                        use_container_width=True):
                st.session_state.current_notebook_id = nb['id']
                st.rerun()
        with col2:
            st.caption(f"by {nb['created_by']}")

# Main content area
if st.session_state.current_notebook_id is None:
    st.info("👆 Select a notebook from the sidebar or create a new one to get started!")
    st.markdown("""
    ## Welcome to Collaborative Markdown Notebook!
    
    This application allows multiple users to collaborate on Markdown documents in real-time:
    
    - 🔄 **Real-time sync**: Changes are automatically saved and synced
    - 🔀 **Conflict resolution**: Smart merge interface handles simultaneous edits
    - 📝 **Markdown support**: Full Markdown rendering with live preview
    - 👥 **Multi-user**: Multiple people can edit the same document
    - 📚 **Persistent storage**: All notebooks saved to SQLite database
    
    ### Getting Started:
    1. Enter your username in the sidebar
    2. Create a new notebook or select an existing one
    3. Start editing and see your changes sync in real-time!
    """)
else:
    # Load current notebook
    notebook = get_notebook(st.session_state.current_notebook_id)
    if not notebook:
        st.error("Notebook not found!")
        st.session_state.current_notebook_id = None
        st.rerun()
    
    # Check for updates from other users
    if notebook['version_hash'] != st.session_state.current_hash:
        if st.session_state.current_content and st.session_state.current_hash:
            # There might be a conflict
            st.session_state.conflict_mode = True
            st.session_state.conflict_data = {
                'local_content': st.session_state.current_content,
                'remote_content': notebook['content'],
                'remote_hash': notebook['version_hash']
            }
        else:
            # First load or no local changes
            st.session_state.current_content = notebook['content']
            st.session_state.current_hash = notebook['version_hash']
    
    # Header with notebook info
    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        st.header(f"📄 {notebook['title']}")
    with col2:
        st.caption(f"Created by: {notebook['created_by']}")
    with col3:
        st.caption(f"Last modified: {notebook['last_modified']}")
    
    # Conflict resolution mode
    if st.session_state.conflict_mode:
        st.error("🔥 **Conflict Detected!** Another user has modified this notebook.")
        
        tab1, tab2, tab3 = st.tabs(["🔀 Resolve Conflict", "👀 View Diff", "📜 Your Version"])
        
        with tab1:
            st.subheader("Choose how to resolve the conflict:")
            
            col1, col2, col3 = st.columns(3)
            with col1:
                if st.button("✅ Accept Server Version", use_container_width=True):
                    st.session_state.current_content = st.session_state.conflict_data['remote_content']
                    st.session_state.current_hash = st.session_state.conflict_data['remote_hash']
                    st.session_state.conflict_mode = False
                    st.success("Accepted server version!")
                    st.rerun()
            
            with col2:
                if st.button("💪 Keep My Version", use_container_width=True):
                    # Force update with local version
                    success, new_hash, _ = update_notebook(
                        st.session_state.current_notebook_id,
                        st.session_state.conflict_data['local_content'],
                        st.session_state.username,
                        st.session_state.conflict_data['remote_hash']
                    )
                    if success:
                        st.session_state.current_hash = new_hash
                        st.session_state.conflict_mode = False
                        st.success("Kept your version!")
                        st.rerun()
                    else:
                        st.error("Another conflict occurred! Please refresh.")
            
            with col3:
                if st.button("🤝 Manual Merge", use_container_width=True):
                    merged = merge_content(
                        notebook['content'],  # base (server version)
                        st.session_state.conflict_data['local_content'],
                        st.session_state.conflict_data['remote_content']
                    )
                    st.session_state.current_content = merged
                    st.session_state.conflict_mode = False
                    st.info("Merged versions - please review and edit as needed!")
                    st.rerun()
        
        with tab2:
            st.subheader("Changes Comparison")
            diff_html = create_diff_html(
                st.session_state.conflict_data['remote_content'],
                st.session_state.conflict_data['local_content']
            )
            st.components.v1.html(diff_html, height=400, scrolling=True)
        
        with tab3:
            st.subheader("Your Current Version")
            st.code(st.session_state.conflict_data['local_content'], language='markdown')
    
    else:
        # Normal editing mode - Full width editor
        st.subheader("✏️ Editor")
        
        # Content editor - Full width
        new_content = st.text_area(
            "Content", 
            value=st.session_state.current_content,
            height=500,
            label_visibility="collapsed",
            help="Type your Markdown content here. Save to see the preview below."
        )
        
        # Save buttons row
        col1, col2, col3 = st.columns([1, 1, 4])
        
        with col1:
            manual_save = st.button("💾 Save Now", use_container_width=True)
        
        with col2:
            preview_mode = st.button("👀 Preview", use_container_width=True)
        
        # Auto-save functionality
        current_time = time.time()
        content_changed = new_content != st.session_state.current_content
        
        if (content_changed and current_time - st.session_state.last_auto_save > 3):  # 3 second delay
            # Attempt to save
            success, new_hash, current_content = update_notebook(
                st.session_state.current_notebook_id,
                new_content,
                st.session_state.username,
                st.session_state.current_hash
            )
            
            if success:
                st.session_state.current_content = new_content
                st.session_state.current_hash = new_hash
                st.session_state.last_auto_save = current_time
                st.success("✅ Auto-saved!")
                time.sleep(1)
                st.rerun()
            else:
                # Conflict detected
                st.session_state.conflict_mode = True
                st.session_state.conflict_data = {
                    'local_content': new_content,
                    'remote_content': current_content,
                    'remote_hash': new_hash
                }
                st.rerun()
        
        elif content_changed:
            st.info("🔄 Auto-saving in 3 seconds...")
        
        # Handle manual save
        if manual_save:
            success, new_hash, current_content = update_notebook(
                st.session_state.current_notebook_id,
                new_content,
                st.session_state.username,
                st.session_state.current_hash
            )
            
            if success:
                st.session_state.current_content = new_content
                st.session_state.current_hash = new_hash
                st.success("✅ Saved successfully!")
                st.rerun()
            else:
                st.error("⚠️ Conflict detected! Another user modified the document.")
                st.session_state.conflict_mode = True
                st.session_state.conflict_data = {
                    'local_content': new_content,
                    'remote_content': current_content,
                    'remote_hash': new_hash
                }
                st.rerun()
        
        # Show preview after save or when preview button is clicked
        if (st.session_state.current_content and 
            (not content_changed or preview_mode)):
            
            st.markdown("---")
            st.subheader("👀 Preview")
            
            # Render markdown with HTML support for colors and formatting
            content_to_preview = st.session_state.current_content
            if content_to_preview:
                try:
                    html_content = markdown.markdown(content_to_preview, 
                                                   extensions=['codehilite', 'fenced_code', 'tables', 'toc'])
                    
                    # Custom CSS for better styling
                    custom_css = """
                    <style>
                    .markdown-preview {
                        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Roboto', sans-serif;
                        line-height: 1.6;
                        max-width: none;
                    }
                    .markdown-preview h1 { 
                        color: #1f1f1f; 
                        border-bottom: 2px solid #e1e4e8; 
                        padding-bottom: 8px;
                        margin-bottom: 16px;
                    }
                    .markdown-preview h2 { 
                        color: #24292e; 
                        border-bottom: 1px solid #e1e4e8; 
                        padding-bottom: 8px;
                        margin-bottom: 16px;
                    }
                    .markdown-preview h3 { color: #24292e; margin-bottom: 12px; }
                    .markdown-preview code {
                        background-color: #f6f8fa;
                        border-radius: 3px;
                        padding: 2px 4px;
                        font-size: 85%;
                    }
                    .markdown-preview pre {
                        background-color: #f6f8fa;
                        border-radius: 6px;
                        padding: 16px;
                        overflow: auto;
                    }
                    .markdown-preview blockquote {
                        border-left: 4px solid #dfe2e5;
                        margin: 0;
                        padding-left: 16px;
                        color: #6a737d;
                    }
                    .markdown-preview table {
                        border-collapse: collapse;
                        width: 100%;
                    }
                    .markdown-preview table th, .markdown-preview table td {
                        border: 1px solid #d1d5da;
                        padding: 8px 12px;
                        text-align: left;
                    }
                    .markdown-preview table th {
                        background-color: #f6f8fa;
                        font-weight: 600;
                    }
                    .markdown-preview ul, .markdown-preview ol {
                        margin-bottom: 16px;
                    }
                    .markdown-preview li {
                        margin-bottom: 4px;
                    }
                    </style>
                    """
                    
                    st.markdown(custom_css, unsafe_allow_html=True)
                    st.markdown(f'<div class="markdown-preview">{html_content}</div>', unsafe_allow_html=True)
                except Exception as e:
                    st.error(f"Markdown rendering error: {e}")
                    st.text(content_to_preview)
            else:
                st.info("No content to preview yet.")
        
        elif content_changed:
            st.info("💡 Save your changes to see the preview below!")
        
        # Formatting Help Section
        with st.expander("📚 Formatting Toolbar Guide"):
            st.markdown("""
            ### 🎯 **Quick Toolbar Reference**
            
            **Text Formatting:**
            - **B** = Bold text  
            - *I* = Italic text
            - U̲ = Underline text
            - S̶ = Strikethrough text
            
            **Structure:**
            - **H1, H2, H3** = Headers (different sizes)
            - **•** = Bullet points  
            - **1.** = Numbered list
            - **❝** = Quote block
            
            **Advanced:**
            - **🎨 Color** = Text color picker
            - **🖍️ Highlight** = Background highlight
            - **</>** = Inline code
            - **🔗** = Insert link
            - **📊** = Insert table
            - **☑** = Todo list with checkboxes
            
            **Layout:**
            - **📏 Line Height** = Spacing between lines
            - **📐 Font Size** = Text size options  
            - **🎯 Center** = Center-align text
            - **➖ Divider** = Horizontal line
            - **📝 Code Block** = Multi-line code
            
            **Quick Tools:**
            - **📅** = Insert current date
            - **🧹** = Clear all content
            
            ### 💡 **Tips:**
            - Click any button to insert formatting at cursor position
            - Use dropdown menus for colors and spacing
            - All formatting uses standard Markdown + HTML
            - Save to see rendered preview below
            """)

        
        # Edit history
        with st.expander("📜 Recent Edit History"):
            history = get_edit_history(st.session_state.current_notebook_id)
            if history:
                for edit in history:
                    st.write(f"**{edit['user']}** - {edit['timestamp']} - `{edit['version_hash'][:8]}...`")
            else:
                st.info("No edit history available.")
        
        # Refresh button for manual sync
        if st.button("🔄 Check for Updates", use_container_width=True):
            st.rerun()

# Footer
st.markdown("---")
st.markdown("""
<div style='text-align: center; color: #666;'>
    <small>
        📝 Collaborative Markdown Notebook | 
        Built with Streamlit, SQLite & difflib | 
        Auto-saves every 3 seconds
    </small>
</div>
""", unsafe_allow_html=True)