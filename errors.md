Error occurred during processing: BCBSofSC 1,633.38.pdf

Traceback (most recent call last):
  File "c:\Users\Tate\Documents\GitHub\VLM-Scan\file_runner_gui_chat.py", line 123, in run
    main.main(file_path)
    ~~~~~~~~~^^^^^^^^^^^
  File "c:\Users\Tate\Documents\GitHub\VLM-Scan\main.py", line 266, in main
    result, time_taken, result_raw, history = follow_up_vlm(history, prompts_list.message_1_all + fixmessage)
                                              ~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "c:\Users\Tate\Documents\GitHub\VLM-Scan\main.py", line 176, in follow_up_vlm
    return ask_vlm(imagepath, prompt, history=history, model=model, num_ctx=num_ctx, noresponse = noresponse)
  File "c:\Users\Tate\Documents\GitHub\VLM-Scan\main.py", line 152, in ask_vlm
    syntax_check(responsedumped)
    ~~~~~~~~~~~~^^^^^^^^^^^^^^^^
  File "c:\Users\Tate\Documents\GitHub\VLM-Scan\main.py", line 67, in syntax_check
    if not set(response["claims"][0]).issubset(allowed):
               ~~~~~~~~~~~~~~~~~~^^^
IndexError: list index out of range
