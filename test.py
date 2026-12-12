import json
import custom_errors
#found unmatched code error
test = {
    "claims": [
        {
            "claim_number": "R9O308VKJ",
            "ada_codes": [
                {
                    "alphanumeric_code": "D4910",
                    "amount_paid": "0.00"
                },
                {
                    "alphanumeric_code": "D1206",
                    "amount_paid": "0.00"
                }
            ]
        },
        {
            "claim_number": "R9P304S01",
            "ada_codes": [
                {
                    "alphanumeric_code": "D4346",
                    "amount_paid": "216.00"
                },
                {
                    "alphanumeric_code": "D1206",
                    "amount_paid": "54.00"
                },
                {
                    "alphanumeric_code": "D0330",
                    "amount_paid": "155.00"
                },
                {
                    "alphanumeric_code": "D0120",
                    "amount_paid": "79.00"
                }
            ]
        },
        {
            "claim_number": "R9S3046K8",
            "ada_codes": [
                {
                    "alphanumeric_code": "D0220",
                    "amount_paid": "23.00"
                },
                {
                    "alphanumeric_code": "D0140",
                    "amount_paid": "60.00"
                }
            ]
        },
        {
            "claim_number": "R9E30A6I1",
            "ada_codes": [
                {
                    "alphanumeric_code": "D1110",
                    "amount_paid": "83.00"
                },
                {
                    "alphanumeric_code": "D0274",
                    "amount_paid": "60.00"
                },
                {
                    "alphanumeric_code": "D0120",
                    "amount_paid": "43.00"
                }
            ]
        },
        {
            "claim_number": "R9A307XA8",
            "ada_codes": [
                {
                    "alphanumeric_code": "D4910",
                    "amount_paid": "0.00"
                }
            ]
        },
        {
            "claim_number": "R9P304R11",
            "ada_codes": [
                {
                    "alphanumeric_code": "D4910",
                    "amount_paid": "0.00"
                },
                {
                    "alphanumeric_code": "D1206",
                    "amount_paid": "0.00"
                },
                {
                    "alphanumeric_code": "D0230",
                    "amount_paid": "23.00"
                },
                {
                    "alphanumeric_code": "D0230",
                    "amount_paid": "23.00"
                },
                {
                    "alphanumeric_code": "D0220",
                    "amount_paid": "23.00"
                },
                {
                    "alphanumeric_code": "D0120",
                    "amount_paid": "43.00"
                }
            ]
        },
        {
            "claim_number": "R9O308VKM",
            "ada_codes": [
                {
                    "alphanumeric_code": "D0270",
                    "amount_paid": "24.00"
                },
                {
                    "alphanumeric_code": "D0220",
                    "amount_paid": "23.00"
                },
                {
                    "alphanumeric_code": "D0140",
                    "amount_paid": "60.00"
                }
            ]
        }
    ]
}
def compare_payment(filepath: str, database: str = "databases/codes_base_proj1.json", output_dir: str = "processing/post_comparison", index: int = 0):
    claimbook = filepath["claims"][index]

    with open(database, "r") as f:
        databason = json.load(f)


    #output_dir = "processing/tattletale_out"

    #cnum = claimbook["claim_number"]
    discrepancies = []

    for code in claimbook["ada_codes"]:
        readcode = [code["alphanumeric_code"]]
        amtpaid = float(code["amount_paid"].replace("$", ""))

        for piece in readcode:
            print(piece)
            if "COMBINED" in piece:
                piece = piece.replace("COMBINED ", "")
                readcode = piece.strip().split(",")

        expected = 0.0
        for piece in readcode:
            if piece in databason.keys():
                expected += float(databason[piece])
            else:
                print(piece)
                raise custom_errors.KeysNameError("Invalid ADA code.")
        
        if amtpaid < expected:
            discrepancy = amtpaid - expected

            result = {
                # "claim_number": cnum,
                "ada_code": str(readcode),
                "amount_paid": amtpaid,
                "expected_amount": expected,
                "discrepancy": discrepancy
            }

            discrepancies.append(result)
            ##print(f"DISCREPANCY FOUND: {result}")
            

    # Create one JSON file per claim, including its discrepancies
    output_file = f"{output_dir}/{filepath.name}"

    with open(output_file, "w") as f:
        json.dump({
            "claim_number": claimbook['claim_number'],
            "discrepancies": (discrepancies if discrepancies else "None")
        }, f, indent=4)

    print(f"Saved {output_file} ({len(discrepancies)} discrepancies)")


for i in range(0, 6):
    compare_payment(test, index=i)