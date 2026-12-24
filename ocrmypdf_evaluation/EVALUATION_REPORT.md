# OCRmyPDF vs. PaddleOCR Evaluation Report
**Project:** Legal Metrology Packaged Commodity Compliance Screening System  
**Date:** October 12, 2026  
**Environment:** Windows 11 64-bit, Python 3.11.9, Isolated Test Directory (`ocrmypdf_evaluation/`)  

---

## 1. Installation & Dependency Status

| Component | Target System Role | Detected Status | Notes |
|---|---|---|---|
| **Python Virtual Environment** | Runtime environment | `backend/.venv` (Python 3.11.9) | Preserved without altering production dependencies |
| **`ocrmypdf` (Python package)** | PDF OCR orchestrator | **v17.13.0 Installed** | Installed in virtual environment for testing |
| **`pypdf` / `img2pdf`** | Image-to-PDF & text extractor | **Installed** | Used for pre-converting label images to PDF |
| **Tesseract OCR (`tesseract.exe`)** | Underlying OCR engine | **MISSING** | Not found on system PATH (`MISSING (Not found on system PATH)`) |
| **Ghostscript (`gswin64c.exe`)** | PDF rasterizer & font injector | **MISSING** | Not found on system PATH (`MISSING (Not found on system PATH)`) |
| **QPDF (`qpdf.exe`)** | PDF structural manipulator | **MISSING** | Not found on system PATH (`MISSING (Not found on system PATH)`) |
| **PaddleOCR (`paddleocr`)** | Existing production OCR | **v2.8.1 Active** | Operational, loaded, multi-pass predictor active |

---

## 2. OCR Execution Status

* **PaddleOCR Execution Status:** **SUCCESSFUL**  
  * Successfully processed both sample label panels (`sample_front.jpg` and `sample_back.jpg`).
  * Yielded polygon bounding boxes, text strings, and individual confidence scores per line.
* **OCRmyPDF Execution Status:** **FAILED (MissingDependencyError)**  
  * Pre-processing step (image to PDF conversion via Pillow) succeeded in **0.1713s** (`sample_front_input.pdf`).
  * Execution of `ocrmypdf.ocr()` aborted immediately with exception:  
    `ocrmypdf.exceptions.MissingDependencyError: Could not find program 'tesseract' on the PATH`
  * OCRmyPDF is an orchestration pipeline rather than a standalone OCR model; it requires native compiled binaries (`tesseract.exe`, `ghostscript`, and `qpdf`) installed on the host OS.

---

## 3. Processing Time Comparison

| Target Image | Input Size | Image-to-PDF Conversion Time | OCRmyPDF Execution Time | PaddleOCR Decode Time | PaddleOCR Accurate Recognition Time |
|---|---|---|---|---|---|
| **`sample_front.jpg`** | 38.2 KB (Front panel) | 0.1713 s | Failed at 0.05 s (`MissingDependencyError`) | 0.0779 s | **11.3793 s** (Reported: 11357 ms) |
| **`sample_back.jpg`** | 42.9 KB (Back panel) | 0.0305 s | Failed at 0.05 s (`MissingDependencyError`) | 0.0709 s | **7.9852 s** (Reported: 7968 ms) |

> **Timing Explanation:**  
> - **Image-to-PDF Conversion Time**: Time required to package raw JPEG bytes into a standard 150 DPI PDF container prior to passing to OCRmyPDF.  
> - **PaddleOCR Decode Time**: Time required to decode JPEG, handle EXIF orientation, and compute quality blur/contrast metrics.  
> - **PaddleOCR Recognition Time**: Multi-pass inference on CPU across original and preprocessed variants (includes text detection DB-net + text recognition CRNN/SVTR + Devanagari detection pass).

---

## 4. Field-Level Comparison & Text Extraction

Below is the verified extraction breakdown on the exact sample commodity package labels:

### A. Front Panel (`sample_front.jpg`)

| Mandatory Declaration Field | Actual Label Text | PaddleOCR Extracted Text | OCRmyPDF Extracted Text | PaddleOCR Confidence | Accuracy / Error Notes |
|---|---|---|---|---|---|
| **Product / Brand Name** | *PREMIUM QUALITY* | `PREMIUM QUALITY` | *N/A (Failed)* | 0.97 | Exact match |
| **Commodity Name** | *Organic Fertilizer* | `Organic Fertilizer` | *N/A (Failed)* | 0.97 | Exact match |
| **Product Description** | *100% Natural Soil Conditioner* | `100%Natural Soil Conditioner` | *N/A (Failed)* | 0.96 | Missing space after `%` |
| **Net Quantity** | *Net Quantity: 5 kg* | `NetQuantity.5 kg` | *N/A (Failed)* | 0.94 | Colon read as dot (`.5 kg`) |
| **Maximum Retail Price (MRP)**| *Maximum Retail Price (MRP): Rs 480.00* | `Maximum Retail Price (MRP): Rs 480.00` | *N/A (Failed)* | 0.99 | Exact match |
| **MRP Tax Declaration** | *(Inclusive of all taxes)* | `(Inclusive of all taxes)` | *N/A (Failed)* | 0.97 | Exact match |
| **Unit Sale Price (USP)** | *Unit Sale Price: Rs 96.00 / kg* | `Unit Sale Price: Rs 96.00 / kg` | *N/A (Failed)* | 0.96 | Exact match |
| **Country of Origin** | *Country of Origin: India* | `CountryofOrigin: India` | *N/A (Failed)* | 0.99 | Space collapsed in `CountryofOrigin` |

### B. Back Panel (`sample_back.jpg`)

| Mandatory Declaration Field | Actual Label Text | PaddleOCR Extracted Text | OCRmyPDF Extracted Text | PaddleOCR Confidence | Accuracy / Error Notes |
|---|---|---|---|---|---|
| **Panel Header** | *PRODUCT DECLARATIONS* | `PRODUCT DECLARATIONS` | *N/A (Failed)* | 1.00 | Exact match |
| **Manufacturer Anchor** | *Manufactured and Packed By:* | `Manufactured and Packed By.` | *N/A (Failed)* | 1.00 | Colon read as dot |
| **Manufacturer Name** | *GreenAgri Inputs Pvt Ltd.* | `GreenAgri Inputs Pvt Ltd.` | *N/A (Failed)* | 0.99 | Exact match |
| **Address Line 1** | *Industrial Estate* | `Industrial Estat` | *N/A (Failed)* | 0.98 | Truncated trailing `e` |
| **Address Line 2 (City, PIN)**| *Coimbatore, Tamil Nadu - 641001* | `batore, Tamil Nadu -641001` | *N/A (Failed)* | 0.99 | Leading `Coim` clipped due to margin |
| **Consumer Care Anchor** | *Consumer Care Cell:* | `Consumer Care Cell:` | *N/A (Failed)* | 0.99 | Exact match |
| **Consumer Care Phone** | *Toll Free: 1800-425-9090* | `Toll Free: 1800-425-9090` | *N/A (Failed)* | 1.00 | Exact match |
| **Consumer Care Email** | *Email: support@greenagri.in* | `Email support@greenagriin` | *N/A (Failed)* | 1.00 | Colon & dot omitted in email domain |
| **Consumer Care Website** | *Website: www.greenagri.in* | `Website: ww.greenagri.in` | *N/A (Failed)* | 0.98 | `www` read as `ww` |
| **Batch / Lot Number** | *Batch No: GF2503* | `Batch N GF2503` | *N/A (Failed)* | 0.99 | `No:` read as `N` |
| **Month & Year of Mfg** | *Mfg Date: 03/2026* | `Mfg Date 03/2026` | *N/A (Failed)* | 0.99 | Colon omitted |
| **Expiry / Best Before** | *Best Before: 24 Months* | `Best Before 24 Months` | *N/A (Failed)* | 0.99 | Colon omitted |

---

## 5. Architectural Comparison for Legal Metrology Screening

| Feature Requirement | Current Implementation (PaddleOCR) | OCRmyPDF (Tesseract + Ghostscript) |
|---|---|---|
| **Primary Input Format** | Raw JPEG, PNG, WebP, Camera Frames | Multi-page PDF documents |
| **Bounding Box Coordinates** | **Native 4-point polygons `[[x,y]*4]`** directly returned per line and word | Generates a hidden text overlay inside a PDF; extracting line-level bounding box polygons requires secondary PDF parsing (`pypdf` / `pdfminer`) |
| **Text Orientation Handling** | Built-in Angle Classifier (fixes 90°, 180°, 270° inverted phone photos) | Relies on Tesseract OSD (Orientation and Script Detection) or `tesseract --psm 0` |
| **Multi-Language (Devanagari)** | Native Hindi recognition pass (`ch_ppocr_mobile_v2.0` / `hi` models) | Requires downloading separate `hin.traineddata` into Tesseract `tessdata/` |
| **External Dependencies** | **Zero C++ binary installs needed** (bundled wheels for Python 3.10/3.11) | **3 heavy system binaries needed** (`tesseract-ocr`, `ghostscript`, `qpdf`) |
| **Suitability for Physical Labels** | **High** (designed specifically for scene text and product labels) | **Low to Moderate** (designed primarily for scanned A4 office documents and books) |

---

## 6. Recommendations & Conclusion

1. **Keep PaddleOCR as the Primary Screening Engine:**
   * PaddleOCR is purpose-built for **Scene Text Recognition (STR)**—namely curved, rotated, low-contrast, or small text printed on physical plastic packages, bottles, cartons, and pouches.
   * PaddleOCR directly returns pixel-level bounding polygons necessary for highlighting violations in the UI (e.g., highlighting missing MRP or Table-I numeral height checks).
   * It runs completely self-contained within Python without external C/C++ system binaries or UAC administrator installer requirements on Windows.

2. **When Would OCRmyPDF / Tesseract Be Worthwhile?**
   * **Inbound Digital PDF Catalogs / E-Commerce Invoice Audit:** If your application is extended in the future to accept multi-page distributor PDF catalogs, invoices, or batch inspection manifests (rather than camera photos of physical packaging), OCRmyPDF is an industry-standard solution for making scanned PDFs searchable and compliant with PDF/A standards.
   * For camera photos of physical retail commodities, Tesseract consistently underperforms modern deep-learning STR detectors (like DB-Net + SVTR in PaddleOCR) on uneven lighting, warped packaging, and stylized branding typography.

3. **Status of Production Application:**
   * All production pipelines, MongoDB models, authentication routes, and the 49 Legal Metrology rules remain intact and untouched.
