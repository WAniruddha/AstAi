# Confirmed birth details from a PDF

F6 starts at accepted F5 commit `269478f8b17cd997a72ebc6d8be899c9b85b8c32`. Open **Import birth details** in the sidebar and upload a text-based AstroSage report. The source table shows each original field label, cell, page number, proposed value and reason. Correct the birth form, check the selected place, coordinates and calculation settings, then select **Confirm and calculate Kundali**. This runs the normal calculator. The resulting chart can generate either report or be saved in the private library.

## Try the fictional example

1. Upload the fictional example. Page 1 contains an annual date in 2024. The proposed birth date should be **29 February 2000** from page 2. The form should show **Pilot PDF**, **00:00:01** and **Pune, Maharashtra**. AstAI should wait for confirmation. [Example PDF](examples/birth-details.pdf)
2. The form starts at Pune’s locked city reference, **18.5204° N, 73.8567° E**. Tick **Use exact birth coordinates (optional)**. The fields should now show the PDF’s **18.52° N, 73.86° E**. The source time zone is **UTC+05:30**. Page 3 declares **Raman** and the selected AstAI ayanamsa is **Lahiri**.
3. Click the minutes in **Time of birth**, press the up arrow once, then press Enter. Check for **00:01:01** and select **Confirm and calculate Kundali**. The **Calculated for** line should show the corrected time and the exact coordinates. The source table should close. At analysis instant **2026-12-01T00:00:00+00:00**, the career guide and life overview use that calculation. Manual entry with the same alias, date, time, city and exact coordinates reproduces the same chart, report content and evidence. Each newly generated report has its own creation time and revision ID.
4. To try cancellation, edit the manual form, upload the sample again and choose **Discard import and use manual entry**. The form restores your edits and the previously confirmed chart remains available. An image-only or unreadable PDF offers another upload or manual entry.

## Supported layout and limits

The reader uses positioned text cells. It recognizes the **Basic Details** natal panel and the adjacent **Traditional** table in the supplied 56-page layout. Row labels, reordered field columns and explicitly headed birth/year columns associate a value with its own cell. The annual forecast and KP sections are excluded. A supplemental value can fill a gap when the names agree or at least two recorded birth facts agree, with no conflicting fact. Different named subjects require separate documents. The review table keeps each cell’s normalized candidate, source page and reason visible during a conflict. The original reference yielded eight populated fields from pages 2 and 3. Automated examples use fictional data.

The reader accepts ISO dates, explicitly labeled date order, unambiguous day-first dates, 24-hour or AM/PM times, decimal coordinates and labeled degrees/minutes/seconds. A date such as **03/04/2000** with unspecified order needs a correction. Hours without minutes stay unresolved. An unknown or ambiguous birthplace requires a state and city choice. Choose **Enter an unlisted Indian city or town** and supply both coordinates when the offline catalog has no entry. The confirmed Indian place uses **Asia/Kolkata** at the entered date. Source offsets, ayanamsa and other source settings stay available for comparison while editing.

When the PDF has coordinates but no verified place, complete the place field and choose **Use coordinates from PDF** to copy the available numbers. Changing the stated state requires a new coordinate choice. Correcting the spelling of an unlisted town preserves its editable position.

Files are limited to **5 MiB, 64 pages and 10 seconds of decoding**. The local decoder runs in a separate process using memory and pipes. Linux also caps its address space at 512 MiB. The app releases the uploaded file after each extraction attempt. Only the source cells needed for review remain in that session until confirmation, discard, reset or idle expiry. Chart storage, model requests and retrieval receive no PDF, filename, narrative or source snippets. Explicit **Save on this device** persists the confirmed chart under the existing retention policy.

Image-only scans, encrypted or malformed files, multiple natal charts and unsupported layouts return a recovery message. Scanned reports require manual entry in this pilot.

## API and verification

Send the raw bytes with media type `application/pdf` to `POST /v1/intake/pdf/preview`. A successful response contains proposed fields and their sources with a `no-store` cache policy. Submit corrected, confirmed birth inputs and an analysis instant through the existing `POST /v1/chart/snapshot` route to calculate.

Run the feature checks with `python -m pytest -q tests/test_pdf_intake.py` and the full suite with `python -m pytest -q`. The accepted F5 baseline passed 186 tests. F6 adds 17 cases covering rotated pages, reordered and indented columns, competing dates, conflicting sources, missing and ambiguous fields, signed coordinates, bounds, fresh-session isolation, discard, idle expiry, saved-place reopening, and corrected import versus manual chart and report generation. Firefox also exercised upload, confirmation and offline guide generation.

The local replay used Python 3.14.4, AstAI 0.7.0 and Swiss Ephemeris 2.10.03. To reproduce the direct dependencies used by the comparison, install the project at the reviewed F6 revision in a fresh environment with the following versions. The replay compares every chart field and every career/life report field except the generation timestamp, revision ID and elapsed time.

```sh
python -m pip install -e ".[dev]" "streamlit==1.67.0" "pypdf==7.2.0" \
  "pyswisseph==2.10.3.2" "reportlab==4.5.1" "pydantic==2.14.4" \
  "fastapi==0.165.0" "httpx==0.28.1" "tzdata==2026.6" "pytest==9.2.0"
python -m pytest -q tests/test_pdf_intake.py -k corrected_import_and_manual_entry
```
