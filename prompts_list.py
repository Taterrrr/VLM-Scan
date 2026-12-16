#July 11; first prompt
#Nov 28; possibly working, needs testing and refinement. Add patient name, alongside checks such as NOT doctor, NOT plan owner


image_intake = """Analyze this EOB (Explanation of Benefits) document. You will be given an instruction to analyze it in future prompts. Output only: ok"""


message_1_all = """
You are now allowed to think.
You are tasked with analyzing this EOB (Explanation of Benefits) document and extracting all relevant claim data.
Treat all images in this chat as belonging to one unified document. Extract data from ALL claims contained within any of the images.
The purpose of this task is to determine, for each individual claim, how much an insurance company paid, and what they paid it for. Payments are organized by ADA code within any claim.
The company may pay by combining patient payment (such as a co-pay) with any other payment. In any such cases, report company payment as the sum of all amounts currently paid.


Payments are structured in the following way: there will be an alphanumeric ADA Code (ex. D0270), alongside the amount the insurance company has paid.
EOB structure follows a few general rules:
1. EOBs are often organized into three sections: a header, a body, and concluding notes
2. The body of the document will almost always be organized into multiple tables.
3. Any individual claim will usually be contained within either one entire table, or one singular row of a table.
4. The amount the insurance company has paid will fall near the end of a row. It will be directly below a label, found in row 1 labeled something similar to any of the following:
    - COVERED AMOUNT
    - PAID
    - AMOUNT ELIGIBLE FOR COVERAGE
    - PAYER PAID
    - X COMPANY PAYS
    - PLAN PAYMENT
Documents will have differing structures, so context clues must be used.
Tables will often span more than one page. If a table spans more than one page, use relevant data from all relevant pages to complete your analysis.
There will often be a column labeled "Non Covered", and possibly another labeled "Patient Resp." Either of those columns represent money NOT yet paid, and should not be included in the sum for that code/claim.


You must also report the following special condition if it is present:
- Explanation present
    - Explanations will be present in a large number of claims. It is necessary to interpret and report them accurately.
    - An explanation may take one of two forms:
        - Form 1, Codeless explanation: There is a note attached to the payment or individual claim that explains why the payment is not as expected. Reasons for this may take any form, though the most common is that the plan does not cover the full amount called for.
        - Form 2, Coded explanation: There is a code attached to a payment, alongside a key within the document. The code will be linked to a reason in the key that the payment was not as called for, similarly to form #1.
    - If an ADA code payment is marked with an explanation, report it by adding a flag to the "flags" array. The flag in this case must be "FLAG_MOLLIFY".
    - Explanations apply solely to the exact ADA code they are linked to. An explanation cannot be associated with more than one code.
    - Only use the MOLLIFY flag once per ADA code, regardless of how many explanations it has attached.

    
For each claim, extract:
- claim_number
- ada_codes
    - alphanumeric_code
    - amount_paid
    - flags
- patient_name


Before extracting data:
1. Identify every separate claim on the page.
3. Extract every claim and ADA code independently.
Do not merge information between claims or codes.

OUTPUT FORMAT - Array of Claim Objects:
Return a JSON object with a top-level "claims" array. Each element in the array represents ONE complete claim object from ONE table. Do not add any additional keys, fields, explanations, or markdown formatting. Structure the JSON as follows:

{
    "claims": [
        {
            "claim_number": "X",
            "ada_codes": [
                {
                    "alphanumeric_code": "X",
                    "amount_paid": "X",
                    "flags": ["X"]
                }
            ]
        }
    ]
}


KEY REQUIREMENTS:
- Return ALL claims found in the image, each in its own object within the "claims" array
- If a field is blank or cannot be identified, report the field as null. if the "flags" array contains no entries, report is as an empty array.
- If a single payment is linked to more than one ADA code, report "alphanumeric_code" as "COMBINED X,X". The only space should be after COMBINED, no extra punctuation should be used, and COMBINED must be in all caps.
- Be specific and extract values exactly as they appear on the document. Do not infer uncertain values from unassociated rows, columns, or tables.
- If a claim appears to have no codes, do not include the claim in the final output.
- If the image appears to have no claims, return an empty "claims" array.
"""

#July 12; Created multiple claim objects per table; for united group
#August 1; working prompt
message_2_united =     """
                Analyze this EOB (Explanation of Benefits) document and extract all claim data. Each table contains a separate claim.

                For each claim, extract:
                - claim_number
                - ada_codes
                    - alphanumeric_code
                    - amount_paid
                
                TABLE IDENTIFICATION:
                - Number tables sequentially from top to bottom: table 1, table 2, table 3, etc.
                - A single image may contain multiple tables (1 to 3 tables per scan)
                - Each table will have its own claim number

                Before extracting data:
                1. Identify every separate claim table on the page.
                2. Count the tables.
                3. Extract every table independently.
                Do not merge information between tables.

                OUTPUT FORMAT - Array of Claim Objects:
                Return a JSON object with a top-level "claims" array. Each element in the array represents ONE complete claim object from ONE table. Do not add any additional keys, fields, explanations, or markdown formatting. Structure the JSON as follows:

                {
                    "claims": [
                        {
                            "claim_number": "X",
                            "ada_codes": [
                                {
                                    "alphanumeric_code": "X",
                                    "amount_paid": "X"
                                }
                            ]
                        }
                    ]
                }


                KEY REQUIREMENTS:
                - Return ALL claims found in the image, each in its own object within the "claims" array
                - If a field is blank or cannot be identified, report the field as null.
                - Be specific and extract values exactly as they appear on the document. Do not infer uncertain values from unassociated rows, columns, or tables.
                - There will be a specific column labeled "AMOUNT PAID". Find amount_paid there and nowhere else.
                - The claim number will be the final string of digits in row 2, column 1 of any given claim table.
                - If a claim appears to have no codes, do not include the claim in the final output.
                - If the image appears to have no claims, return an empty "claims" array.
                """



what_provider = """
Analyze this EOB (Explanation of Benefits) document. You are tasked with determing the company which created it.
If it appears to be from BlueCross Blueshield, output one phrase -- no punctuation, no capitalization:
bcbs
If it does not appear to be from bcbs, output, in the same way,
unsure
"""

message_3_bcbs = """
You are tasked with analyzing this EOB (Explanation of Benefits) document and extracting all relevant claim data.
Treat all images in this chat as belonging to one unified document. Extract data from ALL claims contained within any of the images.
The purpose of this task is to determine, for each individual claim, how much an insurance company paid, and what they paid it for. Payments are organized by ADA code within any claim.
The company may pay by combining patient payment (such as a co-pay) with any other payment. In any such cases, report company payment as the sum of all amounts currently paid.
Payments are structured in the following way: there will be an alphanumeric ADA Code (ex. D0270), alongside the amount the insurance company has paid.
EOB structure follows a few general rules:
1. EOBs are often organized into three sections: a header, a body, and concluding notes
2. The body of the document will almost always be organized into multiple tables.
3. Any individual claim will usually be contained within either one entire table, or one singular row of a table.
4. The amount the insurance company has paid will fall near the end of a row. It will be directly below a label, found in row 1 labeled something similar to any of the following:
    - COVERED AMOUNT
    - PAID
    - AMOUNT ELIGIBLE FOR COVERAGE
    - PAYER PAID
    - X COMPANY PAYS
    - PLAN PAYMENT
Documents will have differing structures, so context clues must be used.

ATTENTION: This document comes from BlueCross Blueshield and may have a few quirks:
1. Text may be small -- however, it should be readable. Read it.
2. There may be large, semi-transparent text across the image that reads "DUPLICATE COPY". Ignore this.
3. Tables do not have traditional formatting. Though they lack lines to separate boxes, data is well-organized and should be read as if it were in a table.
4. Pages of the document may have text at the bottom that reads "CONTINUED ON NEXT PAGE". If this is the case, pair unlabeled data on the next page with the last labeled claim.

Tables will often span more than one page. If a table spans more than one page, use relevant data from all relevant pages to complete your analysis.
There will often be a column labeled "Non Covered", and possibly another labeled "Patient Resp." Either of those columns represent money NOT yet paid, and should not be included in the sum for that code/claim.


For each claim, extract:
- claim_number
- ada_codes
    - alphanumeric_code
    - amount_paid
- patient_name


Before extracting data:
1. Identify every separate claim on the page.
3. Extract every claim and ADA code independently.
Do not merge information between claims or codes.

OUTPUT FORMAT - Array of Claim Objects:
Return a JSON object with a top-level "claims" array. Each element in the array represents ONE complete claim object from ONE table. Do not add any additional keys, fields, explanations, or markdown formatting. Structure the JSON as follows:

{
    "claims": [
        {
            "claim_number": "X",
            "ada_codes": [
                {
                    "alphanumeric_code": "X",
                    "amount_paid": "X"
                }
            ]
        }
    ]
}


KEY REQUIREMENTS:
- Return ALL claims found in the image, each in its own object within the "claims" array
- If a field is blank or cannot be identified, report the field as null.
- Be specific and extract values exactly as they appear on the document. Do not infer uncertain values from unassociated rows, columns, or tables.
- If a claim appears to have no codes, do not include the claim in the final output.
- If the image appears to have no claims, return an empty "claims" array.

Debug step: add a comment within the top-level object. Ex. "comment": "what was found in the document and why no claims were reported, if none were."
"""