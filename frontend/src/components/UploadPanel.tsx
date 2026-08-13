import React, { useState, useRef, ChangeEvent, FormEvent } from 'react';

interface FileData {
  file: File;
  id: string;
}

interface OcrFileResult {
  original_filename: string;
  ocr_success: boolean;
  ocr_error: string | null;
}

interface ClassificationResult {
  type: string;
  confidence: number;
  history_sufficient: boolean;
  history_period_months: number;
  reason: string;
  strong_current_evidence_count: number;
  strong_savings_evidence_count: number;
  evidence: string[];
}

interface ForecastResult {
  status: 'success' | 'skipped' | 'error';
  next_month_total_credit?: number;
  reason?: string;
  input_features?: Record<string, number>;
}

export const UploadPanel: React.FC = () => {
  const [files, setFiles] = useState<FileData[]>([]);
  const [uploadState, setUploadState] = useState<'idle' | 'uploading' | 'success' | 'error'>('idle');
  const [validationError, setValidationError] = useState<string | null>(null);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [uploadedCount, setUploadedCount] = useState<number>(0);
  const [ocrSucceeded, setOcrSucceeded] = useState<number>(0);
  const [ocrFailed, setOcrFailed] = useState<number>(0);
  const [ocrResults, setOcrResults] = useState<OcrFileResult[]>([]);
  const [classificationResult, setClassificationResult] = useState<ClassificationResult | null>(null);
  const [forecastResult, setForecastResult] = useState<ForecastResult | null>(null);
  const [fullAnalysisResult, setFullAnalysisResult] = useState<any>(null);
  const [isGeneratingReport, setIsGeneratingReport] = useState<boolean>(false);
  const [reportError, setReportError] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const isSubmitting = uploadState === 'uploading';

  const handleFileSelect = (e: ChangeEvent<HTMLInputElement>) => {
    setValidationError(null);
    if (e.target.files) {
      const selectedFiles = Array.from(e.target.files);
      
      const validPdfs: File[] = [];
      let hasNonPdf = false;
      let hasDuplicate = false;

      selectedFiles.forEach(file => {
        const isPdf = file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf');
        if (!isPdf) {
          hasNonPdf = true;
          return;
        }

        // Avoid duplicates checking against already selected files and currently processing batch
        const isDuplicateInState = files.some(f => f.file.name === file.name && f.file.size === file.size);
        const isDuplicateInBatch = validPdfs.some(f => f.name === file.name && f.size === file.size);
        
        if (isDuplicateInState || isDuplicateInBatch) {
          hasDuplicate = true;
          return;
        }

        validPdfs.push(file);
      });

      if (hasNonPdf && hasDuplicate) {
        setValidationError('Some files were rejected: Only unique PDF files are allowed.');
      } else if (hasNonPdf) {
        setValidationError('Some files were rejected: Only PDF files are allowed.');
      } else if (hasDuplicate) {
        setValidationError('Some files were rejected: Duplicate files are not allowed.');
      }

      const newFilesData: FileData[] = validPdfs.map(file => ({
        file,
        id: Math.random().toString(36).substring(7) + Date.now().toString()
      }));

      setFiles(prev => [...prev, ...newFilesData]);
      
      // Reset input value to allow selecting the same file again if it was removed
      e.target.value = '';
    }
  };

  const openFilePicker = () => {
    fileInputRef.current?.click();
  };

  const removeFile = (idToRemove: string) => {
    setFiles(prev => prev.filter(f => f.id !== idToRemove));
  };

  const formatFileSize = (bytes: number): string => {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (files.length === 0) return;

    setUploadState('uploading');
    setBackendError(null);
    
    // Create FormData payload for the backend
    const formData = new FormData();
    files.forEach(f => {
      formData.append('statements', f.file);
    });

    try {
      const response = await fetch('http://localhost:5000/api/upload', {
        method: 'POST',
        // Do not set Content-Type header. The browser sets it automatically with the boundary for FormData.
        body: formData,
      });
      
      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.error || 'Upload failed due to a server error.');
      }
      
      setUploadedCount(data.file_count || files.length);
      setOcrSucceeded(data.ocr_succeeded || 0);
      setOcrFailed(data.ocr_failed || 0);
      setOcrResults(data.files || []);
      setClassificationResult(data.classification_result || null);
      setForecastResult(data.forecast || null);
      setFullAnalysisResult(data);
      setUploadState('success');
    } catch (error: any) {
      console.error('Upload failed', error);
      setBackendError(error.message || 'Network error occurred while uploading.');
      setUploadState('error');
    }
  };

  const resetForm = () => {
    setFiles([]);
    setUploadState('idle');
    setValidationError(null);
    setBackendError(null);
    setOcrSucceeded(0);
    setOcrFailed(0);
    setOcrResults([]);
    setClassificationResult(null);
    setForecastResult(null);
    setFullAnalysisResult(null);
    setReportError(null);
  };

  const handleDownloadReport = async () => {
    if (!fullAnalysisResult) return;
    
    setIsGeneratingReport(true);
    setReportError(null);
    
    try {
      const response = await fetch('http://localhost:5000/api/report', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(fullAnalysisResult),
      });
      
      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.error || 'Failed to generate report.');
      }
      
      // Get filename from Content-Disposition if present
      const contentDisposition = response.headers.get('Content-Disposition');
      let filename = 'analysis_report.pdf';
      if (contentDisposition && contentDisposition.includes('filename=')) {
        const match = contentDisposition.match(/filename="?([^"]+)"?/);
        if (match && match[1]) {
          filename = match[1];
        }
      }
      
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (error: any) {
      console.error('Report generation failed', error);
      setReportError(error.message || 'Failed to generate report.');
    } finally {
      setIsGeneratingReport(false);
    }
  };

  const formatINR = (value: number): string => {
    return new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' }).format(value);
  };

  if (uploadState === 'success') {
    return (
      <div className="upload-panel">
        <div style={{ fontSize: '4rem', marginBottom: '1rem' }}>✅</div>
        <h2>Processing Complete</h2>
        <p className="subtitle" style={{ marginTop: '0.5rem', marginBottom: '1rem' }}>
          {uploadedCount} statement{uploadedCount !== 1 ? 's' : ''} received &mdash; {ocrSucceeded} processed successfully{ocrFailed > 0 ? `, ${ocrFailed} failed` : ''}.
        </p>

        {ocrResults.length > 0 && (
          <div className="file-list" style={{ marginBottom: '1.5rem', textAlign: 'left' }}>
            {ocrResults.map((r, i) => (
              <div key={i} className="file-item">
                <div className="file-info">
                  <span className="file-name">{r.original_filename}</span>
                  <span className="file-size" style={{ color: r.ocr_success ? '#4ade80' : '#f87171' }}>
                    {r.ocr_success ? '✓ Processed' : `✗ ${r.ocr_error || 'Failed'}`}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* --- Classification Result --- */}
        {classificationResult && (
          <div style={{
            textAlign: 'left',
            background: 'rgba(255, 255, 255, 0.05)',
            border: '1px solid var(--glass-border)',
            borderRadius: '16px',
            padding: '1.25rem 1.5rem',
            marginBottom: '1rem',
          }}>
            <h3 style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', marginBottom: '1rem', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
              Account Classification
            </h3>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '0.75rem' }}>
              <span style={{
                display: 'inline-block',
                padding: '0.25rem 0.75rem',
                borderRadius: '8px',
                fontSize: '0.85rem',
                fontWeight: 600,
                background: classificationResult.type === 'SAVINGS'
                  ? 'rgba(16, 185, 129, 0.15)'
                  : classificationResult.type === 'CURRENT'
                    ? 'rgba(59, 130, 246, 0.15)'
                    : 'rgba(255, 255, 255, 0.08)',
                color: classificationResult.type === 'SAVINGS'
                  ? '#34d399'
                  : classificationResult.type === 'CURRENT'
                    ? '#60a5fa'
                    : 'var(--text-secondary)',
              }}>
                {classificationResult.type}
              </span>
              <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                {Math.round(classificationResult.confidence * 100)}% confidence
              </span>
            </div>
            <p style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', marginBottom: '0.5rem' }}>
              {classificationResult.reason}
            </p>
            <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', opacity: 0.7 }}>
              Based on {classificationResult.history_period_months} month{classificationResult.history_period_months !== 1 ? 's' : ''} of transaction history
            </p>
          </div>
        )}

        {/* --- Forecast Result --- */}
        {forecastResult && (
          <div style={{
            textAlign: 'left',
            background: 'rgba(255, 255, 255, 0.05)',
            border: '1px solid var(--glass-border)',
            borderRadius: '16px',
            padding: '1.25rem 1.5rem',
            marginBottom: '1.5rem',
          }}>
            <h3 style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', marginBottom: '1rem', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
              Next-Month Forecast
            </h3>
            {forecastResult.status === 'success' && forecastResult.next_month_total_credit != null ? (
              <>
                <p style={{ fontSize: '1.5rem', fontWeight: 700, color: '#34d399', marginBottom: '0.25rem' }}>
                  {formatINR(forecastResult.next_month_total_credit)}
                </p>
                <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                  Predicted total credit for the upcoming month
                </p>
              </>
            ) : (
              <div style={{
                padding: '0.75rem 1rem',
                borderRadius: '10px',
                background: 'rgba(251, 191, 36, 0.1)',
                border: '1px solid rgba(251, 191, 36, 0.25)',
              }}>
                <p style={{ fontSize: '0.85rem', color: '#fbbf24', fontWeight: 500, marginBottom: '0.25rem' }}>
                  Forecast {forecastResult.status === 'skipped' ? 'Skipped' : 'Unavailable'}
                </p>
                <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                  {forecastResult.reason || 'Forecasting could not be performed.'}
                </p>
              </div>
            )}
          </div>
        )}

        {/* --- Download Report Button --- */}
        <div style={{ marginTop: '1.5rem', marginBottom: '1.5rem' }}>
          {reportError && (
            <div style={{ color: 'var(--danger)', fontSize: '0.85rem', marginBottom: '0.75rem' }}>
              Error: {reportError}
            </div>
          )}
          <button 
            type="button" 
            className="submit-btn" 
            onClick={handleDownloadReport}
            disabled={isGeneratingReport}
            style={{ 
              background: 'rgba(255, 255, 255, 0.1)', 
              border: '1px solid var(--glass-border)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: '0.5rem'
            }}
          >
            {isGeneratingReport ? 'Generating Report...' : (
              <>
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
                  <polyline points="7 10 12 15 17 10"></polyline>
                  <line x1="12" y1="15" x2="12" y2="3"></line>
                </svg>
                Download Analysis Report
              </>
            )}
          </button>
        </div>

        <button type="button" className="submit-btn" onClick={resetForm}>
          Start New Batch
        </button>
      </div>
    );
  }

  if (uploadState === 'error') {
    return (
      <div className="upload-panel">
        <div style={{ fontSize: '4rem', marginBottom: '1rem' }}>❌</div>
        <h2>Upload Failed</h2>
        <p className="subtitle" style={{ marginTop: '0.5rem', marginBottom: '2rem', color: 'var(--danger)' }}>
          {backendError || 'There was a problem submitting your files.'}
        </p>
        <button type="button" className="submit-btn" onClick={() => setUploadState('idle')}>
          Try Again
        </button>
      </div>
    );
  }

  return (
    <div className="upload-panel">
      <h1>Upload Bank Statements</h1>
      <p className="subtitle">Securely provide your transaction history to begin</p>

      {/* Hidden file input — triggered programmatically */}
      <input
        ref={fileInputRef}
        type="file"
        multiple
        accept="application/pdf"
        onChange={handleFileSelect}
        disabled={isSubmitting}
        style={{ display: 'none' }}
      />

      {/* Show the dropzone only when no files have been selected yet */}
      {files.length === 0 && (
        <div className="file-input-wrapper" onClick={openFilePicker} style={{ cursor: 'pointer' }}>
          <div className="upload-dropzone">
            <span className="upload-icon">📄</span>
            <span className="instruction">Click to browse or drag files here</span>
            <span className="formats">PDF files only</span>
          </div>
        </div>
      )}

      {validationError && (
        <div className="error-message">
          {validationError}
        </div>
      )}

      {files.length > 0 && (
        <div className="file-list">
          <h3>Selected Statements ({files.length})</h3>
          {files.map(f => (
            <div key={f.id} className="file-item">
              <div className="file-info">
                <span className="file-name">{f.file.name}</span>
                <span className="file-size">{formatFileSize(f.file.size)}</span>
              </div>
              <button 
                type="button" 
                className="remove-btn"
                onClick={() => removeFile(f.id)}
                disabled={isSubmitting}
                aria-label="Remove file"
              >
                ×
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Action buttons — only visible once files are selected */}
      {files.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem', marginTop: '0.5rem' }}>
          <button
            type="button"
            className="submit-btn"
            onClick={openFilePicker}
            disabled={isSubmitting}
            style={{ background: 'transparent', border: '1px solid rgba(255,255,255,0.2)' }}
          >
            + Add More PDFs
          </button>
          <button 
            type="button" 
            className="submit-btn" 
            onClick={handleSubmit}
            disabled={files.length === 0 || isSubmitting}
          >
            {isSubmitting ? 'Processing Statements...' : `Upload All Statements (${files.length})`}
          </button>
        </div>
      )}
    </div>
  );
};
