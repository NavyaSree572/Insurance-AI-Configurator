import os
import pymupdf


def create_demo_property_pdf(output_path: str) -> None:
    """
    Creates a synthetic 2-page Commercial Property Insurance Specification PDF
    containing an intentional deductible-to-limit rule violation (15% > 10%)
    to demonstrate LangGraph's cyclic Validation -> Correction -> Re-Validation loop.
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc = pymupdf.open()
    page_rect = pymupdf.Rect(50, 50, 560, 740)

    # --- PAGE 1: Commercial Property Coverages ---
    page1 = doc.new_page()
    page1_text = """DEMONSTRATION DATA - SYNTHETIC INSURANCE SPECIFICATION
Product Name: Commercial Retail Property Shield
Product ID: PROP-COMM-002
Product Type: Commercial Property Insurance
Effective Version: 1.0

1. PRODUCT OVERVIEW
This product covers brick-and-mortar retail storefronts and warehouse inventory against fire, storm, and business interruption losses.

2. MANDATORY & OPTIONAL COVERAGES
- Building Structure Coverage (ID: BLDG_STRUCT): Mandatory. Coverage Limit: $700,000. Deductible: $35,000. Base Annual Premium: $6,800.
- Business Interruption Loss Coverage (ID: BUS_INTERRUPT): Mandatory. Coverage Limit: $600,000. Deductible: $90,000. Base Annual Premium: $4,100.
- Glass & Signage Rider (ID: GLASS_RIDER): Optional. Coverage Limit: $50,000. Deductible: $2,500. Base Annual Premium: $650.
"""
    page1.insert_textbox(page_rect, page1_text, fontsize=11)

    # --- PAGE 2: Eligibility, Exclusions & Underwriting Rules ---
    page2 = doc.new_page()
    page2_text = """DEMONSTRATION DATA - SYNTHETIC INSURANCE SPECIFICATION (CONTINUED)

3. ELIGIBILITY RULES
- Insured premises must have active UL-certified fire suppression and smoke detection systems.
- Buildings constructed prior to 1975 require a certified electrical wiring inspection within the past 24 months.

4. STANDARD EXCLUSIONS
- Flood damage in FEMA-designated Zone A or Zone V coastal floodplains is excluded.
- Losses resulting from nuclear hazard, war, or government seizure are excluded.

5. VALIDATION & UNDERWRITING RULES
- Deductible amount must never exceed 10% of the coverage limit on any individual coverage.
- Any system-proposed adjustment to financial deductibles requires human underwriter approval prior to activation.
"""
    page2.insert_textbox(page_rect, page2_text, fontsize=11)

    doc.save(output_path)
    doc.close()
    print(f"Successfully generated Commercial Property PDF at: {output_path}")


if __name__ == "__main__":
    create_demo_property_pdf("sample_documents/demo_commercial_property_spec.pdf")