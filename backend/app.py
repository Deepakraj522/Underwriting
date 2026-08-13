import os
import uuid
import re
from datetime import datetime
import requests as http_requests
from flask import Flask, jsonify, request, send_file
from flask_cors import CORS
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

OCR_SPACE_URL = 'https://api.ocr.space/parse/image'


def ocr_pdf(file_path: str, api_key: str) -> dict:
    """
    Send a single PDF to OCR.space and return the result.
    Returns a dict with 'success', 'text', and optionally 'error'.
    """
    try:
        with open(file_path, 'rb') as f:
            response = http_requests.post(
                OCR_SPACE_URL,
                files={'file': (os.path.basename(file_path), f, 'application/pdf')},
                data={
                    'apikey': api_key,
                    'language': 'eng',
                    'isTable': True,
                    'OCREngine': 2,
                    'filetype': 'PDF',
                },
                timeout=120,
            )

        if response.status_code != 200:
            return {'success': False, 'text': None, 'error': f'OCR.space returned HTTP {response.status_code}'}

        result = response.json()

        if result.get('IsErroredOnProcessing'):
            error_msg = '; '.join(result.get('ErrorMessage', [])) if result.get('ErrorMessage') else 'Unknown OCR error'
            return {'success': False, 'text': None, 'error': error_msg}

        parsed = result.get('ParsedResults', [])
        if not parsed:
            return {'success': False, 'text': None, 'error': 'No parsed results returned by OCR.space'}

        # Combine text from all pages of this single PDF
        full_text = '\n'.join(page.get('ParsedText', '') for page in parsed)
        return {'success': True, 'text': full_text, 'error': None}

    except http_requests.exceptions.Timeout:
        return {'success': False, 'text': None, 'error': 'OCR.space request timed out'}
    except Exception as e:
        return {'success': False, 'text': None, 'error': str(e)}

def parse_transactions(ocr_text: str) -> tuple:
    transactions = []
    unparsed_rows = []
    
    if not ocr_text:
        return transactions, unparsed_rows

    lines = ocr_text.split('\n')
    
    # Matches: DATE/TIMESTAMP + AMOUNT + CREDIT/DEBIT + BALANCE
    # Example: 01-May-2026 09:00    42,500.00    CREDIT    42,500.00
    txn_pattern = re.compile(
        r'^\s*'
        r'((?:\d{1,2}[-/ \.][a-zA-Z]{3,}[-/ \.]\d{2,4}|\d{4}[-/ \.]\d{1,2}[-/ \.]\d{1,2})(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?)\s+'  # Group 1: Timestamp
        r'•?((?:-?\d{1,3}(?:,\d{3})*|-?\d+)(?:\.\d+)?)\s+'                                   # Group 2: Amount
        r'(CREDIT|DEBIT)\s+'                                                               # Group 3: Type
        r'•?((?:-?\d{1,3}(?:,\d{3})*|-?\d+)(?:\.\d+)?)',                                     # Group 4: Balance
        re.IGNORECASE
    )
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
            
        match = txn_pattern.search(line)
        if match:
            date_str = match.group(1).strip()
            amount_str = match.group(2).replace(',', '').replace(' ', '')
            type_str = match.group(3).upper()
            balance_str = match.group(4).replace(',', '').replace(' ', '')
            
            # Normalize date
            normalized_date = date_str
            for fmt in ('%d-%b-%Y %H:%M', '%d/%m/%Y %H:%M', '%d-%b-%Y %H:%M:%S', '%Y-%m-%d %H:%M'):
                try:
                    normalized_date = datetime.strptime(date_str, fmt).strftime('%Y-%m-%dT%H:%M:00')
                    break
                except ValueError:
                    pass
            if normalized_date == date_str:
                for fmt in ('%d-%b-%Y', '%d/%m/%Y', '%Y-%m-%d', '%d %b %Y', '%m/%d/%Y'):
                    try:
                        normalized_date = datetime.strptime(date_str, fmt).strftime('%Y-%m-%d')
                        break
                    except ValueError:
                        pass
            
            try:
                amount = float(amount_str)
                balance = float(balance_str)
                
                transactions.append({
                    "timestamp": normalized_date,
                    "amount": abs(amount),
                    "type": type_str,
                    "balance": balance
                })
            except ValueError as e:
                unparsed_rows.append({"parsed": False, "reason": f"Numeric conversion failed: {e}", "raw": line})
        else:
            unparsed_rows.append({"parsed": False, "reason": "Did not match DATE + AMOUNT + CREDIT/DEBIT + BALANCE structure", "raw": line})

    return transactions, unparsed_rows


def create_app():
    app = Flask(__name__)
    
    # Configure API Keys
    app.config['OCR_API_KEY'] = os.environ.get('OCR_API_KEY')
    
    # Enable CORS for the React frontend running on localhost:3000
    CORS(app, resources={r"/*": {"origins": "http://localhost:3000"}})
    
    # Ensure local uploads directory exists
    UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    
    app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
    
    # Minimal endpoint to verify server starts and runs
    @app.route('/health', methods=['GET'])
    def health_check():
        return jsonify({"status": "ok", "message": "Backend is running and ready for Phase 3."})

    @app.route('/api/upload', methods=['POST'])
    def upload_statements():
        if 'statements' not in request.files:
            return jsonify({"success": False, "error": "No files provided under the 'statements' key."}), 400
            
        files = request.files.getlist('statements')
        
        if not files or all(f.filename == '' for f in files):
            return jsonify({"success": False, "error": "No valid files selected."}), 400

        api_key = app.config.get('OCR_API_KEY')
        if not api_key:
            return jsonify({"success": False, "error": "OCR API key is not configured on the server."}), 500

        results = []

        for file in files:
            if file.filename == '':
                continue
                
            # Backend PDF validation
            if not file.filename.lower().endswith('.pdf') or (file.mimetype != 'application/pdf' and file.mimetype != 'application/octet-stream'):
                # Some clients might send application/octet-stream, but we enforce .pdf extension at least
                return jsonify({"success": False, "error": f"Invalid file type for '{file.filename}'. Only PDFs are allowed."}), 415

            # Generate safe unique filename
            original_filename = secure_filename(file.filename)
            unique_id = uuid.uuid4().hex[:8]
            safe_filename = f"{unique_id}_{original_filename}"
            save_path = os.path.join(app.config['UPLOAD_FOLDER'], safe_filename)
            
            file.save(save_path)

            # --- Phase 3: OCR each PDF independently ---
            ocr_result = ocr_pdf(save_path, api_key)
            
            # --- Phase 4.2: Parse Transactions ---
            transactions = []
            unparsed = []
            if ocr_result['success'] and ocr_result['text']:
                transactions, unparsed = parse_transactions(ocr_result['text'])

            results.append({
                "original_filename": file.filename,
                "server_filename": safe_filename,
                "ocr_success": ocr_result['success'],
                "ocr_text": ocr_result['text'],
                "ocr_error": ocr_result['error'],
                "transactions": transactions,
                "unparsed_rows": unparsed
            })

        total = len(results)
        succeeded = sum(1 for r in results if r['ocr_success'])

        # --- Phase 4.3: Normalization and Validation ---
        all_transactions = []
        validation_errors = []
        non_transaction_ocr_lines = []
        duplicate_count = 0
        balance_mismatch_count = 0

        # Collect and validate
        for res in results:
            for tx in res.get("transactions", []):
                tx_copy = tx.copy()
                tx_copy['source_filename'] = res['original_filename']
                
                # Validation
                if tx_copy['amount'] < 0:
                    validation_errors.append({"original_transaction": tx_copy, "reason": "Amount must be positive"})
                    continue
                if tx_copy['type'] not in ('CREDIT', 'DEBIT'):
                    validation_errors.append({"original_transaction": tx_copy, "reason": "Type must be CREDIT or DEBIT"})
                    continue
                
                all_transactions.append(tx_copy)
            
            # Unparsed rows are non-transaction OCR lines (headers, footers, etc.)
            for unp in res.get("unparsed_rows", []):
                non_transaction_ocr_lines.append({"text": unp["raw"], "reason": unp["reason"]})

        # Sort chronologically
        all_transactions.sort(key=lambda x: x['timestamp'])

        # Detect opening balance: first CREDIT where amount == balance
        opening_balance = None
        if all_transactions and all_transactions[0]['type'] == 'CREDIT':
            first_tx = all_transactions[0]
            if abs(first_tx['amount'] - first_tx['balance']) < 0.01:
                opening_balance = first_tx['balance']
                all_transactions = all_transactions[1:]

        # Deduplicate
        unique_transactions = []
        seen = set()
        for tx in all_transactions:
            key = (tx['timestamp'], tx['amount'], tx['type'], tx['balance'])
            if key in seen:
                duplicate_count += 1
                continue
            seen.add(key)
            unique_transactions.append(tx)

        # Balance check
        for i, tx in enumerate(unique_transactions):
            if i == 0:
                if opening_balance is not None:
                    expected = opening_balance + tx['amount'] if tx['type'] == 'CREDIT' else opening_balance - tx['amount']
                    diff = tx['balance'] - expected
                    if abs(diff) < 0.01:
                        tx['balance_check'] = {"valid": True, "difference": 0.0}
                    else:
                        tx['balance_check'] = {"valid": False, "difference": round(diff, 2)}
                        balance_mismatch_count += 1
                else:
                    tx['balance_check'] = {"valid": True, "difference": 0.0}
            else:
                prev_balance = unique_transactions[i-1]['balance']
                expected = prev_balance + tx['amount'] if tx['type'] == 'CREDIT' else prev_balance - tx['amount']
                diff = tx['balance'] - expected
                if abs(diff) < 0.01:
                    tx['balance_check'] = {"valid": True, "difference": 0.0}
                else:
                    tx['balance_check'] = {"valid": False, "difference": round(diff, 2)}
                    balance_mismatch_count += 1

        # --- Phase 4.4: Determine Actual Transaction History Period ---
        history_info = None
        if unique_transactions:
            try:
                first_str = unique_transactions[0]['timestamp']
                last_str = unique_transactions[-1]['timestamp']
                
                earliest = datetime.fromisoformat(first_str)
                latest = datetime.fromisoformat(last_str)
                
                days_covered = (latest - earliest).days
                calendar_months_covered = (latest.year - earliest.year) * 12 + (latest.month - earliest.month) + 1
                
                history_info = {
                    "earliest_transaction": first_str,
                    "latest_transaction": last_str,
                    "calendar_months_covered": calendar_months_covered,
                    "days_covered": days_covered
                }
            except Exception as e:
                history_info = {"error": f"Failed to calculate history period: {e}"}
        else:
            history_info = {"error": "No valid transactions to determine history period"}

        # --- Phase 5.1: Behavioural Feature Analysis ---
        from behaviour_analyzer import analyze_behaviour
        behavioural_features = analyze_behaviour(unique_transactions, history_info, opening_balance)

        # --- Phase 5.2: Behavioural Classification ---
        from classifier import classify, summarize_classification
        classification_data = classify(behavioural_features)
        
        # --- Phase 5.3: Classification Result Summary ---
        classification_result = summarize_classification(classification_data, history_info)

        # --- Phase 6: Inline Forecasting ---
        # Isolated so a forecast failure never breaks Phases 1–5
        forecast_result = None
        try:
            from forecast_adapter import build_forecast_features
            from forecast_service import predict_next_month

            # Assemble the same structure the adapter expects
            phase5_output = {
                "behavioural_features": behavioural_features,
                "classification_result": classification_result
            }
            forecast_features = build_forecast_features(phase5_output)
            prediction = predict_next_month(forecast_features)
            forecast_result = {
                "status": "success",
                "next_month_total_credit": prediction,
                "input_features": forecast_features
            }
        except ValueError as ve:
            forecast_result = {
                "status": "skipped",
                "reason": str(ve)
            }
        except Exception as e:
            forecast_result = {
                "status": "error",
                "reason": f"Forecasting failed: {str(e)}"
            }

        return jsonify({
            "success": True,
            "message": f"Processed {total} statement(s): {succeeded} OCR succeeded, {total - succeeded} failed.",
            "file_count": total,
            "ocr_succeeded": succeeded,
            "ocr_failed": total - succeeded,
            "files": results,
            "data_quality": {
                "valid_transaction_count": len(unique_transactions),
                "non_transaction_ocr_lines": len(non_transaction_ocr_lines),
                "invalid_transaction_count": len(validation_errors),
                "duplicate_count": duplicate_count,
                "balance_mismatch_count": balance_mismatch_count,
                "opening_balance": opening_balance
            },
            "history": history_info,
            "behavioural_features": behavioural_features,
            "classification_data": classification_data,
            "classification_result": classification_result,
            "forecast": forecast_result,
            "transactions": unique_transactions,
            "validation_errors": validation_errors,
            "non_transaction_lines": non_transaction_ocr_lines
        }), 201
        
        # --- Phase 6: Forecasting Endpoint ---
    @app.route('/api/forecast', methods=['POST'])
    def forecast():
        if not request.is_json:
            return jsonify({"success": False, "error": "Request must be JSON."}), 400
            
        features = request.get_json()
        if not features:
            return jsonify({"success": False, "error": "Empty JSON payload."}), 400
            
        from forecast_service import predict_next_month
        try:
            prediction = predict_next_month(features)
            return jsonify({
                "success": True,
                "forecast": {
                    "next_month_total_credit": prediction
                }
            })
        except ValueError as e:
            return jsonify({"success": False, "error": str(e)}), 400
        except Exception as e:
            return jsonify({"success": False, "error": f"Internal server error during forecasting: {str(e)}"}), 500

    # --- Phase 7: Report Generation Endpoint ---
    @app.route('/api/report', methods=['POST'])
    def generate_report():
        if not request.is_json:
            return jsonify({"success": False, "error": "Request must be JSON."}), 400
            
        analysis_result = request.get_json()
        if not analysis_result:
            return jsonify({"success": False, "error": "Empty JSON payload."}), 400
            
        from report_service import generate_analysis_report
        try:
            pdf_path = generate_analysis_report(analysis_result)
            return send_file(
                pdf_path,
                mimetype='application/pdf',
                as_attachment=True,
                download_name=os.path.basename(pdf_path)
            )
        except Exception as e:
            return jsonify({"success": False, "error": f"Internal server error during report generation: {str(e)}"}), 500

    return app

if __name__ == '__main__':
    app = create_app()
    app.run(host='0.0.0.0', port=5000, debug=True)
