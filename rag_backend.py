import time
import requests
import streamlit as st
from pinecone import Pinecone
from google import genai
from sentence_transformers import SentenceTransformer

# Constants
PINECONE_INDEX_NAME = "my-rag-index" 
MAX_HISTORY_LENGTH = 10 

class CareerAdviceRAG:
    def __init__(self, pinecone_key, google_key):
        self.pc = Pinecone(api_key=pinecone_key)
        self.index = self.pc.Index(PINECONE_INDEX_NAME)
        self.client = genai.Client(api_key=google_key)
        
        # NOTE: Ensure this model matches what you used to create your index!
        # If your index was made with OpenAI, you must use OpenAI embeddings here.
        self.model = SentenceTransformer('avsolatorio/GIST-large-Embedding-v0')
        
        self.conversation_history = []
        
        # Load Adzuna Keys
        self.adzuna_id = st.secrets.get("ADZUNA_APP_ID")
        self.adzuna_key = st.secrets.get("ADZUNA_APP_KEY")

    def gist_embed(self, text):
        return self.model.encode(text).tolist()

    def fetch_jobs(self, query_term, location="us"):
        """Fetch jobs from Adzuna."""
        if not self.adzuna_id or not self.adzuna_key:
            return []
        
        url = "http://api.adzuna.com/v1/api/jobs/us/search/1"
        params = {
            "app_id": self.adzuna_id, 
            "app_key": self.adzuna_key, 
            "results_per_page": 3, 
            "what": query_term, 
            "where": location, 
            "content-type": "application/json"
        }
        try:
            r = requests.get(url, params=params)
            return [
                {
                    "title": item.get('title'),
                    "company": item.get('company', {}).get('display_name'),
                    "location": item.get('location', {}).get('display_name'),
                    "url": item.get('redirect_url')
                } for item in r.json().get('results', [])
            ]
        except:
            return []

    def retrieval(self, query: str, top_k: int = 5):
        """
        Retrieves chunks. 
        Fixed to fall back to raw metadata if specific text keys aren't found.
        """
        # Embed ONLY the query (standardizing on GIST as per your setup)
        query_embedding = self.gist_embed(query)

        try:
            results = self.index.query(
                vector=query_embedding, 
                top_k=top_k, 
                include_metadata=True
            )
            
            chunks = []
            context_text_list = []
            
            for match in results.get('matches', []):
                meta = match.get('metadata', {})
                
                # --- ROBUST TEXT EXTRACTION ---
                # 1. Try common keys for the text content
                text_content = meta.get('text', meta.get('chunk_text', meta.get('content', '')))
                
                # 2. FAILSAFE: If we still don't have text, use the ENTIRE metadata.
                # This ensures the LLM gets the info even if we guessed the key name wrong.
                if not text_content:
                    text_content = str(meta)
                
                # Format for LLM
                title = meta.get('title', 'Podcast Segment')
                context_text_list.append(f"Source ({title}):\n{text_content}")
                
                # Format for UI (Sources Expander)
                chunks.append({
                    "title": title, 
                    "snippet": str(text_content)[:200] + "..."
                })
            
            return "\n\n".join(context_text_list), chunks

        except Exception as e:
            print(f"Retrieval Error: {e}")
            # Return empty string and empty list on crash so app doesn't break
            return "", []

    def generate_response(self, full_input_string: str):
        """
        Parses the UI input to separate User Query from System Profile.
        """
        # 1. INTELLIGENT PARSING
        real_user_query = full_input_string
        system_profile_context = ""
        
        if "[SYSTEM CONTEXT:" in full_input_string:
            try:
                parts = full_input_string.split("]\n\n")
                if len(parts) == 2:
                    system_profile_context = parts[0] + "]"
                    real_user_query = parts[1]
            except:
                pass

        # 2. Update History
        self.conversation_history.append({"role": "user", "content": real_user_query})
        if len(self.conversation_history) > MAX_HISTORY_LENGTH:
            self.conversation_history = self.conversation_history[-MAX_HISTORY_LENGTH:]

        # 3. Retrieval
        context_text, relevant_chunks = self.retrieval(real_user_query)
        
        # 4. Job Search
        job_term = "Internship"
        if "Career Goal:" in system_profile_context:
            try: 
                job_term = system_profile_context.split("Career Goal:")[1].split(".")[0].strip()
            except: 
                pass
        
        found_jobs = self.fetch_jobs(job_term)

        # 5. Prompt
        history_text = "\n".join([f"{msg['role']}: {msg['content']}" for msg in self.conversation_history])
        
        final_prompt = f"""
        You are an expert Career Advisor. 
        
        {system_profile_context}
        
        INSTRUCTIONS:
        1. Answer the user's question using the PODCAST TRANSCRIPTS provided below.
        2. Quote or reference specific advice from the transcripts where possible.
        3. If the transcripts do not contain the answer, explicitly state: "The podcast transcripts don't cover this directly," and then provide general professional advice.
        4. Keep the tone encouraging but professional.

        PODCAST TRANSCRIPTS (Ground Truth):
        {context_text}
        
        CONVERSATION HISTORY:
        {history_text}
        
        CURRENT USER QUESTION:
        {real_user_query}
        """

        # 6. Call LLM with DEBUGGING ENABLED
        answer = "" 
        max_retries = 3
        last_error_message = "Unknown Error"
        
        for attempt in range(max_retries):
            try:
                response = self.client.models.generate_content(
                    model="gemini-2.5-flash-lite", 
                    contents=final_prompt
                )
                answer = response.text
                break # Success, exit loop
            except Exception as e:
                last_error_message = str(e)
                # Retry ONLY on temporary server issues
                if "429" in last_error_message or "503" in last_error_message:
                    time.sleep(2 ** attempt)
                    print(f"Retrying... ({attempt+1})")
                else:
                    # If it's a Permission/Key/Model error, stop immediately
                    break

        # If we failed to get an answer, Return the ACTUAL ERROR
        if not answer:
            answer = f"⚠️ **Error:** {last_error_message}\n\nPlease check your API Key and billing status."
            # Also printing to console for debugging
            print(f"CRITICAL LLM FAILURE: {last_error_message}")

        self.conversation_history.append({"role": "assistant", "content": answer})
        
        return {
            "answer": answer,
            "chunks": relevant_chunks,
            "jobs": found_jobs
        }
    
    def clear_conversation(self):
        """Clear the conversation history."""
        self.conversation_history = []