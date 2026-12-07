import os
import pymupdf


def create_demo_motor_pdf(output_path: str) -> None:
    """
    Creates a clearly labeled synthetic 2-page Motor Insurance Product
    Specification PDF with proper margin wrapping.
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc = pymupdf.open()

    # Define a printable rectangle inside standard Letter margins (left=50, top=50, right=560, bottom=740)
    page_rect = pymupdf.Rect(50, 50, 560, 740)

    # --- PAGE 1: Product Overview & Coverages ---
    page1 = doc.new_page()
    page1_text = """DEMONSTRATION DATA - SYNTHETIC INSURANCE SPECIFICATION
Product Name: Personal Vehicle Protection Plan
Product ID: AUTO-DEMO-001
Product Type: Motor Insurance
Effective Version: 1.0

1. PRODUCT OVERVIEW
This specification defines configuration rules for private passenger motor vehicles. Eligible vehicles must be under 12 years of age and used strictly for personal commuting.

2. MANDATORY & OPTIONAL COVERAGES
- Collision Coverage (ID: COLLISION): Mandatory. Coverage Limit: $500,000. Deductible: $10,000. Base Annual Premium: $4,500.
- Comprehensive Theft & Weather Coverage (ID: COMPREHENSIVE): Optional. Coverage Limit: $300,000. Deductible: $5,000. Base Annual Premium: $2,200.
- Third-Party Bodily Injury Liability (ID: TP_LIABILITY): Mandatory. Coverage Limit: $1,000,000. Deductible: $0. Base Annual Premium: $3,100.
"""
    page1.insert_textbox(page_rect, page1_text, fontsize=11)

    # --- PAGE 2: Eligibility, Exclusions & Business Rules ---
    page2 = doc.new_page()
    page2_text = """DEMONSTRATION DATA - SYNTHETIC INSURANCE SPECIFICATION (CONTINUED)

3. ELIGIBILITY RULES
- Minimum driver age is 21 years old.
- Drivers with more than 2 at-fault accidents in the past 36 months are ineligible.
- Commercial rideshare usage (e.g., taxi or delivery) is strictly ineligible under this product.

4. STANDARD EXCLUSIONS
- Intentional damage caused by the policyholder is excluded.
- Mechanical breakdown, normal wear and tear, and tire punctures are excluded.
- Driving under the influence (DUI) voids all collision and comprehensive payouts.

5. VALIDATION & STATE RULES
- Deductible amount must never exceed 10% of the coverage limit.
- For high-value policies where Third-Party Liability exceeds $750,000, senior underwriter approval is required prior to activation.
"""
    page2.insert_textbox(page_rect, page2_text, fontsize=11)

    doc.save(output_path)
    doc.close()
    print(f"Successfully generated clean wrapped PDF at: {output_path}")


if __name__ == "__main__":
    create_demo_motor_pdf("sample_documents/demo_motor_insurance_spec.pdf")