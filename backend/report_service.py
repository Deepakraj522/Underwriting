import os
from datetime import datetime
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

def format_currency(value):
    if value is None:
        return "N/A"
    try:
        # Simple formatting for Indian Rupees
        # In a full app, might use babel, but this handles basic grouping
        val_str = f"{value:,.2f}"
        return f"₹{val_str}"
    except (ValueError, TypeError):
        return "N/A"

def generate_analysis_report(analysis_result: dict) -> bytes:
    """
    Generates a PDF underwriting analysis report based on the provided analysis result.
    Saves the report to the reports/ directory and returns the bytes.
    """
    # Create reports directory if it doesn't exist
    reports_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'reports')
    os.makedirs(reports_dir, exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"underwriting_report_{timestamp}.pdf"
    filepath = os.path.join(reports_dir, filename)
    
    doc = SimpleDocTemplate(filepath, pagesize=letter,
                            rightMargin=72, leftMargin=72,
                            topMargin=72, bottomMargin=18)
    
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name='CenterTitle', alignment=1, fontSize=16, spaceAfter=20, fontName='Helvetica-Bold'))
    styles.add(ParagraphStyle(name='SectionHeader', fontSize=12, spaceAfter=10, spaceBefore=15, fontName='Helvetica-Bold', textColor=colors.darkblue))
    styles.add(ParagraphStyle(name='NormalText', fontSize=10, spaceAfter=5))
    
    elements = []
    
    # Extract data safely
    files = analysis_result.get('files', [])
    source_filename = files[0].get('original_filename', 'Unknown') if files else 'Unknown'
    
    history = analysis_result.get('history', {})
    earliest = history.get('earliest_transaction', 'Unknown')
    latest = history.get('latest_transaction', 'Unknown')
    analysis_period = f"{earliest[:10]} to {latest[:10]}" if earliest != 'Unknown' else "Unknown"
    
    data_quality = analysis_result.get('data_quality', {})
    
    beh = analysis_result.get('behavioural_features', {})
    stats = beh.get('transaction_statistics', {})
    balances = beh.get('balance_features', {})
    monthly = beh.get('monthly_features', [])
    repeated = beh.get('repeated_amount_features', [])
    
    cls_res = analysis_result.get('classification_result', {})
    forecast = analysis_result.get('forecast', {})
    
    # A. REPORT HEADER
    elements.append(Paragraph("UNDERWRITING ANALYSIS REPORT", styles['CenterTitle']))
    elements.append(Paragraph(f"<b>Source Statement:</b> {source_filename}", styles['NormalText']))
    elements.append(Paragraph(f"<b>Analysis Period:</b> {analysis_period}", styles['NormalText']))
    elements.append(Spacer(1, 10))
    
    # B. DATA QUALITY
    elements.append(Paragraph("Data Quality", styles['SectionHeader']))
    dq_data = [
        ["Valid Transactions", str(data_quality.get('valid_transaction_count', 0))],
        ["Invalid Transactions", str(data_quality.get('invalid_transaction_count', 0))],
        ["Duplicates Detected", str(data_quality.get('duplicate_count', 0))],
        ["Balance Mismatches", str(data_quality.get('balance_mismatch_count', 0))],
    ]
    if data_quality.get('opening_balance') is not None:
        dq_data.append(["Opening Balance", format_currency(data_quality.get('opening_balance'))])
        
    t_dq = Table(dq_data, colWidths=[200, 200])
    t_dq.setStyle(TableStyle([('GRID', (0,0), (-1,-1), 1, colors.lightgrey),
                              ('BACKGROUND', (0,0), (0,-1), colors.whitesmoke)]))
    elements.append(t_dq)
    elements.append(Spacer(1, 10))
    
    # C. TRANSACTION SUMMARY
    elements.append(Paragraph("Transaction Summary", styles['SectionHeader']))
    # Handle month-end balance (use most recent month if available)
    month_end_balance = monthly[-1].get('month_end_balance') if monthly else 0
    
    ts_data = [
        ["Total Credit Amount", format_currency(stats.get('total_credit_amount'))],
        ["Total Debit Amount", format_currency(stats.get('total_debit_amount'))],
        ["Credit Count", str(stats.get('total_credit_count', 0))],
        ["Debit Count", str(stats.get('total_debit_count', 0))],
        ["Average Credit", format_currency(stats.get('average_credit_amount'))],
        ["Average Debit", format_currency(stats.get('average_debit_amount'))],
        ["Total Transaction Count", str(stats.get('total_transaction_count', 0))],
        ["Average Balance", format_currency(balances.get('average_balance'))],
        ["Month-End Balance (Recent)", format_currency(month_end_balance)]
    ]
    t_ts = Table(ts_data, colWidths=[200, 200])
    t_ts.setStyle(TableStyle([('GRID', (0,0), (-1,-1), 1, colors.lightgrey),
                              ('BACKGROUND', (0,0), (0,-1), colors.whitesmoke)]))
    elements.append(t_ts)
    elements.append(Spacer(1, 10))
    
    # D. ACCOUNT CLASSIFICATION — PHASE 5
    elements.append(Paragraph("Account Classification (Phase 5)", styles['SectionHeader']))
    cls_data = [
        ["Classification Type", cls_res.get('type', 'Unknown')],
        ["Confidence", f"{cls_res.get('confidence', 0)*100:.0f}%"],
        ["History Sufficient", str(cls_res.get('history_sufficient', False))],
        ["History Period (Months)", str(cls_res.get('history_period_months', 0))],
        ["Strong Current Evidence", str(cls_res.get('strong_current_evidence_count', 0))],
        ["Strong Savings Evidence", str(cls_res.get('strong_savings_evidence_count', 0))],
        ["Reason", cls_res.get('reason', 'N/A')]
    ]
    # Reason can be long, so we use a Paragraph inside the table
    cls_data[-1][1] = Paragraph(cls_data[-1][1], styles['NormalText'])
    
    t_cls = Table(cls_data, colWidths=[200, 250])
    t_cls.setStyle(TableStyle([('GRID', (0,0), (-1,-1), 1, colors.lightgrey),
                               ('BACKGROUND', (0,0), (0,-1), colors.whitesmoke),
                               ('VALIGN', (0,0), (-1,-1), 'TOP')]))
    elements.append(t_cls)
    elements.append(Spacer(1, 10))
    
    # E. BEHAVIOURAL EVIDENCE
    # Only if available
    if cls_res.get('evidence'):
        elements.append(Paragraph("Behavioural Evidence", styles['SectionHeader']))
        for ev in cls_res.get('evidence', []):
            elements.append(Paragraph(f"• {ev}", styles['NormalText']))
            
        # Add recurring pattern details if they exist
        if repeated:
            debit_patterns = [p for p in repeated if p.get("type") == "DEBIT"]
            if debit_patterns:
                best = max(debit_patterns, key=lambda x: x.get("occurrence_count", 0))
                elements.append(Spacer(1, 5))
                elements.append(Paragraph(f"<b>Top Recurring Debit:</b> {format_currency(best.get('amount'))} ({best.get('occurrence_count')} occurrences)", styles['NormalText']))
        elements.append(Spacer(1, 10))
        
    # F. NEXT-MONTH FORECAST — PHASE 6
    elements.append(Paragraph("Next-Month Forecast (Phase 6)", styles['SectionHeader']))
    forecast_status = forecast.get('status', 'Unavailable')
    
    fc_data = [
        ["Forecast Status", forecast_status.title()]
    ]
    if forecast_status == 'success':
        fc_data.append(["Predicted Total Credit", format_currency(forecast.get('next_month_total_credit'))])
        
    if forecast.get('reason'):
        fc_data.append(["Reason/Message", Paragraph(forecast.get('reason'), styles['NormalText'])])
        
    t_fc = Table(fc_data, colWidths=[200, 250])
    t_fc.setStyle(TableStyle([('GRID', (0,0), (-1,-1), 1, colors.lightgrey),
                              ('BACKGROUND', (0,0), (0,-1), colors.whitesmoke),
                              ('VALIGN', (0,0), (-1,-1), 'TOP')]))
    elements.append(t_fc)
    elements.append(Spacer(1, 10))
    
    # G. FINAL SUMMARY
    elements.append(Paragraph("Final Summary", styles['SectionHeader']))
    
    c_type = cls_res.get('type', 'UNCLASSIFIED')
    summary_text = f"The account exhibits <b>{c_type}</b> behaviour. "
    
    if forecast_status == 'success':
        summary_text += f"The forecasted total credit for next month is <b>{format_currency(forecast.get('next_month_total_credit'))}</b>. "
    else:
        summary_text += "A reliable next-month forecast could not be generated. "
        
    if not cls_res.get('history_sufficient', False):
        summary_text += "<b>Limitation:</b> The available transaction history is insufficient for robust analysis."
        
    elements.append(Paragraph(summary_text, styles['NormalText']))
    
    # Footer - reportlab way to add static footer is via PageTemplate, but simple appending at end is okay for a basic report if it fits
    # Alternatively, use build with a canvasmaker or onPage callback. 
    # For simplicity, we just add it to the end of the elements if it's a short report.
    # A robust way is an onFirstPage / onLaterPages callback
    
    def add_footer(canvas, doc):
        canvas.saveState()
        canvas.setFont('Helvetica', 9)
        canvas.drawString(72, 30, "Generated by Underwriting Analysis System")
        canvas.restoreState()
        
    doc.build(elements, onFirstPage=add_footer, onLaterPages=add_footer)
    
    # Read the generated PDF bytes
    with open(filepath, 'rb') as f:
        pdf_bytes = f.read()
        
    # We optionally can return the filepath and let flask send_file use it, 
    # but the requirement says "Return the generated PDF as a downloadable response using Flask's send_file"
    # We will return the filepath so app.py can use send_file
    return filepath
