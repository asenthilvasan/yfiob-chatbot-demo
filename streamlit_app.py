import torch
# WORKAROUND: Fix for Streamlit + PyTorch conflict
# This prevents Streamlit from crashing when inspecting torch internal classes
try:
    torch.classes.__path__ = []
except:
    pass

import streamlit as st
# Assuming your file is named rag_backend.py based on context. 
# If it is named RAG.py, change this import to: from RAG import CareerAdviceRAG
from rag_backend import CareerAdviceRAG

# ==========================================
# 1. CONFIG & STYLING
# ==========================================

st.set_page_config(
    page_title="Career Pathfinder AI",
    page_icon="🎓",
    layout="wide"
)

# Custom CSS for Dark Theme and Chat Bubbles
st.markdown("""
<style>
    /* Global Styles */
    .stApp {
        background-color: #0e1117;
        color: #FAFAFA;
    }
    
    /* Chat Container styling */
    .chat-container {
        display: flex;
        flex-direction: column;
        gap: 1rem;
        padding-bottom: 100px;
    }
    
    /* Bubble Base Styles */
    .chat-bubble {
        padding: 15px 20px;
        border-radius: 15px;
        margin-bottom: 10px;
        max-width: 80%;
        line-height: 1.5;
        font-family: sans-serif;
        font-size: 16px;
    }
    
    /* User Bubble (Right Aligned, Blue) */
    .user-bubble {
        background-color: #2b5c8a;
        color: white;
        margin-left: auto;
        border-bottom-right-radius: 2px;
        text-align: right;
    }
    
    /* Assistant Bubble (Left Aligned, Dark Grey) */
    .assistant-bubble {
        background-color: #262730;
        color: #e0e0e0;
        margin-right: auto;
        border-bottom-left-radius: 2px;
        border: 1px solid #3c3c3c;
    }
    
    /* Source text styling */
    .source-box {
        background-color: #1e1e1e;
        border-left: 3px solid #ffbd45;
        padding: 10px;
        margin-top: 10px;
        font-size: 0.85em;
        color: #cccccc;
    }
</style>
""", unsafe_allow_html=True)

# ==========================================
# 2. SESSION STATE INITIALIZATION
# ==========================================

if 'rag_system' not in st.session_state:
    # Initialize connection using secrets
    try:
        st.session_state.rag_system = CareerAdviceRAG(
            st.secrets["PINECONE_API_KEY"], 
            st.secrets["GOOGLE_API_KEY"]
        )
    except Exception as e:
        st.error(f"Error initializing RAG Backend: {e}")

if 'chat_history' not in st.session_state:
    st.session_state.chat_history = []

if 'student_profile' not in st.session_state:
    st.session_state.student_profile = {}
    
if 'profile_saved' not in st.session_state:
    st.session_state.profile_saved = False

# ==========================================
# 3. SIDEBAR: STUDENT PROFILE
# ==========================================

with st.sidebar:
    st.title("👤 Student Profile")
    st.markdown("Customize your advice engine.")
    
    with st.form("profile_form"):
        name_input = st.text_input("Name", value=st.session_state.student_profile.get("name", ""))
        
        year_input = st.selectbox(
            "Current Year",
            options=["First year", "Second year", "Junior", "Senior", "Graduate", "Career Changer"],
            index=0
        )
        
        major_input = st.text_input("Major", value=st.session_state.student_profile.get("major", ""), placeholder="e.g. Computer Science")
        
        # KEY CHANGE: Added Location Input for Job Search
        location_input = st.text_input("Preferred Location", value=st.session_state.student_profile.get("location", "Remote"), placeholder="e.g. New York, Remote")
        
        goal_input = st.text_input("Career Goal", value=st.session_state.student_profile.get("career_goal", ""), placeholder="e.g. UX Designer")
        
        interests_input = st.multiselect(
            "Interests",
            options=["AI/ML", "Web Dev", "Finance", "Healthcare", "Design", "Management", "Startups"],
            default=st.session_state.student_profile.get("interests", [])
        )
        
        # Save Button
        if st.form_submit_button("Save / Update Profile"):
            st.session_state.student_profile = {
                "name": name_input,
                "year": year_input,
                "major": major_input,
                "location": location_input, # Save location
                "career_goal": goal_input,
                "interests": interests_input
            }
            st.session_state.profile_saved = True
            st.success("Profile Saved!")

    st.markdown("---")
    
    # Clear Conversation
    if st.button("Clear Conversation"):
        if 'rag_system' in st.session_state:
            st.session_state.rag_system.clear_conversation()
        st.session_state.chat_history = []
        st.rerun()

# ==========================================
# 4. MAIN CHAT AREA
# ==========================================

st.title("🎓 Career Advisor")
st.markdown("Ask questions about internships, classes, and career paths. I'll use your profile to find relevant advice from podcast transcripts.")

# Container for chat history
chat_placeholder = st.container()

with chat_placeholder:
    if not st.session_state.chat_history:
        st.markdown("<div style='text-align:center; color:#666; margin-top:40px;'>No messages yet. Configure your profile and ask a question!</div>", unsafe_allow_html=True)

    for msg in st.session_state.chat_history:
        if msg["role"] == "user":
            st.markdown(f"""
            <div class="chat-bubble user-bubble">
                <b>You</b><br>{msg["content"]}
            </div>
            """, unsafe_allow_html=True)
        else:
            # Render Assistant Bubble
            st.markdown(f"""
            <div class="chat-bubble assistant-bubble">
                <b>Advisor</b><br>{msg["content"]}
            </div>
            """, unsafe_allow_html=True)
            
            # 1. Render Jobs (New Feature)
            if "jobs" in msg and msg["jobs"]:
                st.markdown("#### 💼 Recommended Jobs")
                # Create a horizontal scroll or grid layout for jobs
                cols = st.columns(3)
                for i, job in enumerate(msg["jobs"][:3]): # Show top 3
                    with cols[i]:
                        st.markdown(f"""
                        <div style="background-color: #262730; padding: 10px; border-radius: 5px; border: 1px solid #444; height: 150px; overflow: hidden;">
                            <div style="font-weight: bold; font-size: 0.9rem; color: #fff;">{job['title']}</div>
                            <div style="font-size: 0.8rem; color: #aaa; margin-bottom: 5px;">{job['company']}</div>
                            <div style="font-size: 0.8rem; color: #888;">📍 {job['location']}</div>
                            <a href="{job['url']}" target="_blank" style="display: block; margin-top: 10px; color: #4da6ff; text-decoration: none; font-size: 0.8rem;">View Job ↗</a>
                        </div>
                        """, unsafe_allow_html=True)
                st.markdown("---")

            # 2. Render Sources
            if "chunks" in msg and msg["chunks"]:
                with st.expander("📚 Sources / Relevant Snippets"):
                    st.write(msg["chunks"])

# ==========================================
# 5. INPUT & LOGIC
# ==========================================

user_input = st.chat_input("Ask a career question...")

if user_input:
    # 1. Update UI immediately
    st.session_state.chat_history.append({"role": "user", "content": user_input})
    
    # 2. Construct Query with Profile Context
    if st.session_state.profile_saved:
        p = st.session_state.student_profile
        interests_str = ", ".join(p.get('interests', []))
        
        # Context string hidden from user but seen by LLM
        context_header = (
            f"[SYSTEM CONTEXT: The user is a {p.get('year')} student majoring in {p.get('major')}. "
            f"Career Goal: {p.get('career_goal')}. Interests: {interests_str}. "
            f"Please tailor the answer to this profile.]\n\n"
        )
        final_query = context_header + user_input
    else:
        final_query = user_input
        st.toast("Tip: Save your profile in the sidebar for better answers!", icon="💡")

    # 3. Process with RAG
    with st.spinner("Analyzing transcripts and finding jobs..."):
        try:
            # CORRECTED CALL: Assign to a single variable 'result'
            result = st.session_state.rag_system.generate_response(final_query)
            
            # Append Assistant Response to History
            st.session_state.chat_history.append({
                "role": "assistant", 
                "content": result["answer"],        # Access via key
                "chunks": result["chunks"],         # Access via key
                "jobs": result.get("jobs", [])      # Access via key
            })
            
            st.rerun()
            
        except Exception as e:
            st.error(f"An error occurred: {e}")