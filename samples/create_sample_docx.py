"""Run once to create sample_errors.docx."""
from docx import Document
doc = Document()
doc.add_heading("DocuCheck Sample Document", 0)
doc.add_paragraph("1. Introduction")
doc.add_paragraph("2. Scope")
doc.add_paragraph("4. Results")
doc.add_paragraph("The team are ready to recieve the final file.")
doc.add_paragraph("This is is an example with extra  spaces .")
doc.add_paragraph("The meeting date is 31/02/2026.")
doc.save("sample_errors.docx")
