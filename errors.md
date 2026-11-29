Error occurred during processing: Aetna 1,038.00_1_1_1_1_1_1_1_1.pdf

Traceback (most recent call last):
  File "c:\Users\Tate\Documents\GitHub\VLM-Scan\file_runner_gui_chat.py", line 123, in run
    main.main(file_path)
    ~~~~~~~~~^^^^^^^^^^^
  File "c:\Users\Tate\Documents\GitHub\VLM-Scan\main.py", line 369, in main
    compare_payment(filepath, "databases/codes_base_proj1.json")
    ~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "c:\Users\Tate\Documents\GitHub\VLM-Scan\main.py", line 228, in compare_payment
    raise custom_errors.KeysNameError("Invalid ADA code.")
custom_errors.KeysNameError: Invalid ADA code.


checking syntax
VLM OUT: 
{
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

Time Taken: 95.49 seconds.
Tables: 7
D0110
