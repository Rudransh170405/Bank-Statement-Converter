from flask import Flask, render_template, request, send_file
import pdfplumber
import pandas as pd
import os
import re
import uuid
import smtplib
from email.message import EmailMessage

app = Flask(__name__)
UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Email config (use Gmail app password or SMTP service)
EMAIL_ADDRESS = "your_email@gmail.com"
EMAIL_PASSWORD = "your_app_password"

def clean_data(df):
    df = df.dropna(how='all')
    df.columns = [str(c).strip().lower() for c in df.columns]
    col_map = {}
    for c in df.columns:
        if re.search("date", c):
            col_map[c] = "Date"
        elif re.search("description|particulars|details", c):
            col_map[c] = "Description"
        elif re.search("amount|credit|debit", c):
            col_map[c] = "Amount"
        elif re.search("balance", c):
            col_map[c] = "Balance"
    df = df.rename(columns=col_map)
    df = df[[c for c in ["Date", "Description", "Amount", "Balance"] if c in df.columns]]
    return df

def categorize_transaction(description, amount):
    desc = description.lower() if description else ""
    if "salary" in desc or "credit" in desc:
        return "Income"
    elif amount < 0 or "payment" in desc or "debit" in desc:
        return "Expense"
    else:
        return "Transfer"

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        files = request.files.getlist('pdf_files')
        if not files:
            return "No files uploaded!"

        all_data_frames = []
        for file in files:
            file_path = os.path.join(UPLOAD_FOLDER, str(uuid.uuid4()) + "_" + file.filename)
            file.save(file_path)

            data_frames = []
            with pdfplumber.open(file_path) as pdf:
                for page in pdf.pages:
                    table = page.extract_table()
                    if table:
                        df = pd.DataFrame(table[1:], columns=table[0])
                        df = clean_data(df)
                        data_frames.append(df)

            if data_frames:
                final_df = pd.concat(data_frames, ignore_index=True)
                final_df["Amount"] = final_df["Amount"].replace('[^\d.-]', '', regex=True).astype(float)
                if "Balance" in final_df.columns:
                    final_df["Balance"] = final_df["Balance"].replace('[^\d.-]', '', regex=True).astype(float)
                final_df["Category"] = final_df.apply(lambda x: categorize_transaction(x.get("Description",""), x["Amount"]), axis=1)
                all_data_frames.append(final_df)

        if not all_data_frames:
            return "No tables detected in uploaded PDFs!"

        combined_df = pd.concat(all_data_frames, ignore_index=True)
        excel_path = os.path.join(UPLOAD_FOLDER, "converted_" + str(uuid.uuid4()) + ".xlsx")
        combined_df.to_excel(excel_path, index=False)

        # Optional: send Excel via email
        user_email = request.form.get("email")
        if user_email:
            msg = EmailMessage()
            msg['Subject'] = 'Your Converted Bank Statement'
            msg['From'] = EMAIL_ADDRESS
            msg['To'] = user_email
            msg.set_content("Attached is your converted bank statement Excel file.")
            with open(excel_path, 'rb') as f:
                msg.add_attachment(f.read(), maintype='application', subtype='vnd.openxmlformats-officedocument.spreadsheetml.sheet', filename="Bank_Statement.xlsx")

            with smtplib.SMTP_SSL('smtp.gmail.com', 465) as smtp:
                smtp.login(EMAIL_ADDRESS, EMAIL_PASSWORD)
                smtp.send_message(msg)

        return send_file(excel_path, as_attachment=True)

    return render_template("index.html")
    
if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
