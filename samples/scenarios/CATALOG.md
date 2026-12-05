# MSCONS 13017 test scenarios

86 interchanges, generated from `tests/scenarios.py` (checked by `tests/test_scenarios.py`). Message date checks use "now" = 2026-12-02 12:00 UTC.

Send one: `curl -i -X POST localhost:8000/mscons-messages -H 'Content-Type: text/plain' --data-binary @samples/scenarios/V01_....edi`

Open [`explained.html`](explained.html) in a browser to read every scenario segment by segment, with what each segment means and which rule applies.

## Valid: 201 Created

| ID | Scenario | Rule | API reports |
|---|---|---|---|
| [V01](V01_Challenge_file_with_corrected_UNT__true_value__sel.edi) | Challenge file with corrected UNT (true value, self-reading) | AHB p24-29 | valid |
| [V02](V02_Summer_time__usage_time_22_00_UTC___00_00_German_t.edi) | Summer time: usage time 22:00 UTC = 00:00 German time | [UB1], AHB ch. 4 | valid |
| [V03](V03_Reading_date_as_date_time__format_303.edi) | Reading date as date-time (format 303) | [134] [130] MIG p34 | valid |
| [V04](V04_Reading_date_equal_to_the_UTC_date_of_the_usage_ti.edi) | Reading date equal to the UTC date of the usage time (0 days) | [133] 0 or 1 day, compared on CCYYMMDD as written | valid |
| [V05](V05_Substitute_value__67__with_method_Z32_and_reason_Z.edi) | Substitute value (67) with method Z32 and reason Z40 | [92] [4P] MIG p40, p44 | valid |
| [V06](V06_Substitute_value_by_interpolation_after_a_grid_out.edi) | Substitute value by interpolation after a grid outage | MIG p40, p44 | valid |
| [V07](V07_True_value_without_any_STS_segment.edi) | True value without any STS segment | STS is optional for 220 | valid |
| [V08](V08_Plausibility_note__vacancy__Z33_Z84.edi) | Plausibility note: vacancy (Z33 Z84) | [5P] MIG p38 | valid |
| [V09](V09_Device_change__DTM_60_instead_of_a_reading_date.edi) | Device change: DTM+60 instead of a reading date | [128] [129] AHB 13.4 | valid |
| [V10](V10_Device_change_across_the_clock_change__24_5_h_gap.edi) | Device change across the clock change (24.5 h gap, < 25 h) | [130] AHB ch. 4 | valid |
| [V11](V11_Two_registers_HT_NT__1_8_1__1_8_2__at_a_location_n.edi) | Two registers HT/NT (1.8.1, 1.8.2) at a location not in master data | SG9 repeats, [501] | valid |
| [V12](V12_Feed_in_register_2_8_0_at_a_location_not_in_master.edi) | Feed-in register 2.8.0 at a location not in master data | [501] | valid |
| [V13](V13_Two_messages__UNH__in_one_interchange__UNZ_2.edi) | Two messages (UNH) in one interchange, UNZ+2 | UNZ 0036 | valid |
| [V14](V14_No_UNA_service_string__default_separators.edi) | No UNA service string (default separators) | ISO 9735 | valid |
| [V15](V15_Whole_interchange_on_one_line.edi) | Whole interchange on one line | ISO 9735 | valid |
| [V16](V16_Windows_line_endings__CRLF.edi) | Windows line endings (CRLF) | ISO 9735 | valid |
| [V17](V17_Escaped___in_the_document_number__DOC__2026_000123.edi) | Escaped + in the document number (DOC?+2026-000123) | release character ? | valid |
| [V18](V18_Test_interchange__UNB_0035___1.edi) | Test interchange (UNB 0035 = 1) | [155] S | valid |
| [V19](V19_GS1_market_partner_IDs__code_lists_14___9.edi) | GS1 market partner IDs (code lists 14 / 9) | UNB 0007, [117] | valid |
| [V20](V20_Quantity_zero.edi) | Quantity zero | [902] >= 0 | valid |
| [V21](V21_Integer_quantity___exactly_3_decimals.edi) | Integer quantity / exactly 3 decimals | [906] | valid |

## Rejected at CONTRL level: 422 (interchange is broken)

| ID | Scenario | Rule | API reports |
|---|---|---|---|
| [C01](C01_Original_challenge_file__UNT_says_16__message_has.edi) | Original challenge file: UNT says 16, message has 17 | UNT 0074 | CONTRL: UNT_COUNT_MISMATCH |
| [C02](C02_UNT_reference_differs_from_UNH.edi) | UNT reference differs from UNH | UNT 0062 | CONTRL: UNT_REFERENCE_MISMATCH |
| [C03](C03_UNZ_message_count_wrong.edi) | UNZ message count wrong | UNZ 0036 | CONTRL: UNZ_COUNT_MISMATCH |
| [C04](C04_UNZ_reference_differs_from_UNB.edi) | UNZ reference differs from UNB | UNZ 0020 | CONTRL: UNZ_REFERENCE_MISMATCH |
| [C05](C05_UNZ_missing.edi) | UNZ missing |  | CONTRL: UNZ_MISSING |
| [C06](C06_UNB_missing.edi) | UNB missing |  | CONTRL: UNB_MISSING |
| [C07](C07_UNT_missing.edi) | UNT missing |  | CONTRL: UNT_MISSING, MANDATORY_MISSING |
| [C08](C08_Last_segment_has_no_terminator.edi) | Last segment has no terminator |  | CONTRL: SYNTAX_ERROR |
| [C09](C09_Lower_case_segment_tag__qty.edi) | Lower-case segment tag (qty) |  | CONTRL: SYNTAX_ERROR |
| [C10](C10_Release_character___at_the_very_end.edi) | Release character ? at the very end |  | CONTRL: SYNTAX_ERROR |
| [C11](C11_Segment_order__DTM_137_before_BGM.edi) | Segment order: DTM+137 before BGM | MIG p3 | CONTRL: MANDATORY_MISSING, SEGMENT_NOT_ALLOWED_HERE, SEGMENT_MISSING |
| [C12](C12_Mandatory_BGM_missing.edi) | Mandatory BGM missing | MIG p3 | CONTRL: MANDATORY_MISSING, SEGMENT_MISSING |
| [C13](C13_Mandatory_UNS_missing.edi) | Mandatory UNS missing | MIG p17 | CONTRL: MAX_REPEAT_EXCEEDED, SEGMENT_NOT_ALLOWED_HERE, MANDATORY_MISSING, SEGMENT_MISSING |
| [C14](C14_PIA_twice_in_one_line_item__max_1.edi) | PIA twice in one line item (max 1) | MIG p3 MaxWdh | CONTRL: MAX_REPEAT_EXCEEDED, SEGMENT_REPEATED |
| [C15](C15_Segment_that_MSCONS_does_not_have__FTX.edi) | Segment that MSCONS does not have (FTX) | MIG p3 | CONTRL: SEGMENT_NOT_ALLOWED_HERE |
| [C16](C16_Quantity_is_not_numeric.edi) | Quantity is not numeric | QTY 6060 n..35 | CONTRL: INVALID_FORMAT, CONDITION_VIOLATED |
| [C17](C17_UNB_preparation_date_too_short__YYMM.edi) | UNB preparation date too short (YYMM) | UNB 0017 n6 | CONTRL: INVALID_FORMAT |
| [C18](C18_Document_number_longer_than_35_characters.edi) | Document number longer than 35 characters | BGM 1004 an..35 | CONTRL: INVALID_FORMAT |
| [C19](C19_Quantity_qualifier_empty.edi) | Quantity qualifier empty | QTY 6063 M | CONTRL: MANDATORY_ELEMENT, ELEMENT_MISSING |
| [C20](C20_Unsupported_MIG_version__UNH_____2_4.edi) | Unsupported MIG version (UNH ...:2.4) | UNH 0057 | CONTRL: NO_RULE_SET |
| [C21](C21_Segment_between_UNT_and_UNZ.edi) | Segment between UNT and UNZ |  | CONTRL: SEGMENT_OUTSIDE_MESSAGE |
| [C22](C22_Three_market_partners_in_SG2__BDEW_allows_2.edi) | Three market partners in SG2 (BDEW allows 2) | MIG p3 SG2 BDEW MaxWdh 1+1 | CONTRL: MAX_REPEAT_EXCEEDED, SEGMENT_REPEATED |
| [C23](C23_Group_count_demo__2_SG1__10_SG2__15_SG6__5_SG7__6.edi) | Group-count demo: 2 SG1, 10 SG2, 15 SG6, 5 SG7, 6 SG8, 10 SG9, 20 SG10 | MIG p3 BDEW MaxWdh, [2001], [131] | CONTRL: MAX_REPEAT_EXCEEDED, SEGMENT_REPEATED, SEGMENT_MISSING, SEGMENT_NOT_IN_USE_CASE |
| [C24](C24_Position_number_with_a_letter__LIN_A.edi) | Position number with a letter (LIN+A) | MIG p29 LIN 1082 BDEW n..6 | CONTRL: INVALID_FORMAT, CONDITION_VIOLATED |
| [C25](C25_Position_numbers_skip_one__LIN_1__then_LIN_3.edi) | Position numbers skip one (LIN+1, then LIN+3) | MIG p29 (Positionsnummer wird hochgezählt) | CONTRL: POSITION_NUMBER_OUT_OF_SEQUENCE |
| [C26](C26_Position_number_repeated__LIN_1_twice.edi) | Position number repeated (LIN+1 twice) | MIG p29 (Positionsnummer wird hochgezählt) | CONTRL: POSITION_NUMBER_OUT_OF_SEQUENCE |
| [C27](C27_Numbering_starts_at_0__LIN_0.edi) | Numbering starts at 0 (LIN+0) | MIG p29, AHB [908] (1 bis n) | CONTRL: POSITION_NUMBER_OUT_OF_SEQUENCE, CONDITION_VIOLATED |

## Rejected at APERAK level: 422 (business content breaks the AHB)

| ID | Scenario | Rule | API reports |
|---|---|---|---|
| [A01](A01_Pr_fidentifikator_13018__not_13017.edi) | Prüfidentifikator 13018 (not 13017) | Challenge scope: only 13017 | APERAK: USE_CASE_NOT_SUPPORTED |
| [A02](A02_Substitute_value_without_method_and_reason.edi) | Substitute value without method and reason | [92] MIG p40 | APERAK: SEGMENT_MISSING |
| [A03](A03_Substitute_value_without_reason__Z40.edi) | Substitute value without reason (Z40) | [92] MIG p44 | APERAK: SEGMENT_MISSING |
| [A04](A04_Substitute_method_on_a_true_value.edi) | Substitute method on a true value | [92] | APERAK: SEGMENT_NOT_ALLOWED |
| [A05](A05_Reading_date_on_a_substitute_value.edi) | Reading date on a substitute value | DTM+9 [93] | APERAK: SEGMENT_NOT_ALLOWED |
| [A06](A06_Substitute_value_sent_by_a_supplier.edi) | Substitute value sent by a supplier | QTY 67 [35] ∨ ([32] ∧ [77]) | APERAK: CODE_CONDITION_VIOLATED |
| [A07](A07_Customer_self_reading__Z83__on_a_substitute_value.edi) | Customer self-reading (Z83) on a substitute value | [5P] | APERAK: CODE_CONDITION_VIOLATED |
| [A08](A08_Unknown_status_code_Z99.edi) | Unknown status code Z99 |  | APERAK: CODE_NOT_ALLOWED |
| [A09](A09_Quantity_type_201__proposed_value__not_in_13017.edi) | Quantity type 201 (proposed value) not in 13017 | QTY 6063 | APERAK: CODE_NOT_ALLOWED, SEGMENT_NOT_ALLOWED |
| [A10](A10_Provisional_value__Z18__without_configuration_ID.edi) | Provisional value (Z18) without configuration ID | [35] ∧ [113] | APERAK: CODE_CONDITION_VIOLATED |
| [A11](A11_Negative_quantity.edi) | Negative quantity | [902] | APERAK: CONDITION_VIOLATED |
| [A12](A12_Four_decimal_places.edi) | Four decimal places | [906] | APERAK: CONDITION_VIOLATED |
| [A13](A13_Unit_given_in_QTY__KWH.edi) | Unit given in QTY (KWH) |  | APERAK: ELEMENT_NOT_ALLOWED |
| [A14](A14_Usage_time_23_00_German_time_instead_of_00_00.edi) | Usage time 23:00 German time instead of 00:00 | [UB1] | APERAK: CONDITION_VIOLATED |
| [A15](A15_Usage_time_three_days_before_the_reading_date.edi) | Usage time three days before the reading date | [133] | APERAK: CONDITION_VIOLATED |
| [A15b](A15b_Reading_date_two_days_after_the_usage_time_s_CCYYM.edi) | Reading date two days after the usage time's CCYYMMDD | [133]: 20261031 (UTC) vs 20261102 = 2 days | APERAK: CONDITION_VIOLATED |
| [A16](A16_Usage_time_after_the_message_date.edi) | Usage time after the message date | [495] | APERAK: CONDITION_VIOLATED |
| [A17](A17_Usage_time__DTM_7__missing.edi) | Usage time (DTM+7) missing | DTM+7 | APERAK: SEGMENT_MISSING |
| [A18](A18_Message_date_in_the_future.edi) | Message date in the future | [494] | APERAK: CONDITION_VIOLATED |
| [A19](A19_Message_date_not_in_UTC___01.edi) | Message date not in UTC (+01) | [931] | APERAK: CONDITION_VIOLATED |
| [A20](A20_Reading_date_after_the_message_date.edi) | Reading date after the message date | [135] | APERAK: CONDITION_VIOLATED |
| [A21](A21_Reading_date_and_device_change_time_together.edi) | Reading date and device-change time together |  | APERAK: SEGMENT_NOT_ALLOWED |
| [A22](A22_Device_change_more_than_24_h_from_the_usage_time.edi) | Device change more than 24 h from the usage time | [130] | APERAK: CONDITION_VIOLATED |
| [A23](A23_Metering_location_ID_in_the_wrong_format.edi) | Metering location ID in the wrong format | [951] | APERAK: CONDITION_VIOLATED |
| [A24](A24_Meter_number__RFF_MG__missing.edi) | Meter number (RFF+MG) missing | [131] | APERAK: SEGMENT_MISSING |
| [A25](A25_OBIS_code_not_in_master_data_of_the_location.edi) | OBIS code not in master data of the location | [566] | APERAK: CONDITION_VIOLATED |
| [A26](A26_OBIS_code_not_in_the_13017_code_list__1_0_3_8_0.edi) | OBIS code not in the 13017 code list (1-0:3.8.0) | [501] | APERAK: CONDITION_VIOLATED |
| [A27](A27_PIA_code_type_not_SRW.edi) | PIA code type not SRW |  | APERAK: CODE_NOT_ALLOWED |
| [A28](A28_Sender_in_NAD_MS_differs_from_UNB.edi) | Sender in NAD+MS differs from UNB | AHB ch. 2 p7 | APERAK: PARTNER_MISMATCH |
| [A29](A29_MP_ID_with_12_digits.edi) | MP-ID with 12 digits | [117] | APERAK: CONDITION_VIOLATED |
| [A30](A30_UNB_application_reference_not_VL.edi) | UNB application reference not VL |  | APERAK: CODE_NOT_ALLOWED |
| [A31](A31_UNB_control_reference_in_lower_case.edi) | UNB control reference in lower case | [918] | APERAK: CONDITION_VIOLATED |
| [A32](A32_UNB_character_set_UNOA_instead_of_UNOC.edi) | UNB character set UNOA instead of UNOC |  | APERAK: CODE_NOT_ALLOWED |
| [A33](A33_CCI_segment__not_used_in_13017.edi) | CCI segment (not used in 13017) |  | APERAK: SEGMENT_NOT_IN_USE_CASE |
| [A34](A34_Two_delivery_points__SG5__in_one_message.edi) | Two delivery points (SG5) in one message | [2001] | APERAK: SEGMENT_REPEATED |
| [A35](A35_BGM_message_function_1_instead_of_9.edi) | BGM message function 1 instead of 9 |  | APERAK: CODE_NOT_ALLOWED |
| [A36](A36_BGM_document_type_Z34_instead_of_7.edi) | BGM document type Z34 instead of 7 |  | APERAK: CODE_NOT_ALLOWED |
| [A37](A37_Message_date_in_format_102_instead_of_303.edi) | Message date in format 102 instead of 303 |  | APERAK: CONDITION_VIOLATED, CODE_NOT_ALLOWED |
