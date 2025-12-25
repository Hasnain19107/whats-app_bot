import os
import json
import requests
from flask import Flask, request
from twilio.twiml.messaging_response import MessagingResponse
import google.generativeai as genai
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from PIL import Image
import io

app = Flask(__name__)

# --- CONFIGURATION FROM ENV VARIABLES ---
# We use os.environ because we can't upload secret files to GitHub
GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY")
SHEET_NAME = os.environ.get("SHEET_NAME", "SlipData")

# Load Google Credentials from a String (Environmental Variable) instead of a file
google_creds_json = os.environ.get("GOOGLE_CREDENTIALS")
creds_dict = json.loads(google_creds_json) if google_creds_json else None

genai.configure(api_key=GOOGLE_API_KEY)
model = genai.GenerativeModel('gemini-1.5-flash')

def add_to_sheet(data_list):
    if not creds_dict:
        return "Error: No Google Credentials found."
    
    scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_dict, scope)
    client = gspread.authorize(creds)
    sheet = client.open(SHEET_NAME).sheet1
    sheet.append_row(data_list)
    return "Saved successfully!"

@app.route("/whatsapp", methods=['POST'])
def whatsapp_reply():
    msg = request.form.get('Body').strip()
    num_media = int(request.form.get('NumMedia', 0))
    resp = MessagingResponse()

    # 1. HANDLE IMAGE (Handwritten Slip)
    if num_media > 0:
        media_url = request.form.get('MediaUrl0')
        response = requests.get(media_url)
        img = Image.open(io.BytesIO(response.content))

        prompt = """
        Extract data from this handwritten slip. 
        Format strictly as: Date, Item, Amount
        Example output: 2025-10-25, Cement, 500
        Do not add any other words.
        """
        
        try:
            ai_response = model.generate_content([prompt, img])
            extracted_text = ai_response.text.strip()
            
            # We send the data back to the user to copy/paste or confirm
            # This makes the bot "Stateless" (Vercel compatible)
            resp.message(f"I read:\n{extracted_text}\n\nTo save this, Reply with:\nSAVE {extracted_text}")
        except Exception as e:
            resp.message(f"Error reading image: {str(e)}")

    # 2. HANDLE TEXT (Saving Data)
    elif msg.upper().startswith("SAVE"):
        # Format expected: "SAVE 2024-10-25, Cement, 500"
        try:
            data_part = msg[4:].strip() # Remove "SAVE"
            data_row = [x.strip() for x in data_part.split(',')]
            
            if len(data_row) >= 3:
                result = add_to_sheet(data_row)
                resp.message(f"✅ {result}")
            else:
                resp.message("Error: Format must be 'Date, Item, Amount'")
        except Exception as e:
            resp.message(f"System Error: {str(e)}")
            
    else:
        resp.message("Send a photo of a slip to begin.")

    return str(resp)

# Vercel requires app to be available, but we don't use app.run()
