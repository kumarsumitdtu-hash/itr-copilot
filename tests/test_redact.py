from itr_copilot.privacy import redact


def test_pan_aadhaar_mobile_email_are_replaced():
    text = ("My PAN is ABCDE1234F, aadhaar 2345 6789 0123, phone +91 98765 43210, "
            "mail ravi.k@example.com. Salary 18 lakh.")
    out, found = redact(text)
    for secret in ("ABCDE1234F", "2345 6789 0123", "98765 43210", "ravi.k@example.com"):
        assert secret not in out
    assert found == {"email": 1, "Aadhaar": 1, "mobile number": 1, "PAN": 1}
    assert "Salary 18 lakh" in out


def test_lowercase_pan_and_hyphenated_aadhaar():
    out, found = redact("pan abcde1234f and 2345-6789-0123")
    assert "[PAN]" in out and "[Aadhaar]" in out and found["PAN"] == 1


def test_amounts_and_normal_questions_are_untouched():
    for q in ("My salary is 1800000 with 150000 in 80C. Old or new regime?",
              "I sold units for 2500000 on 2026-03-12 and bought for 1800000",
              "TDS 162500, refund 12000, income 12,00,000", "ITR-2 or ITR-3 for FY 2025-26?"):
        out, found = redact(q)
        assert out == q and not found, q


def test_aadhaar_does_not_start_with_0_or_1_and_ten_digit_mobile_only_from_6():
    out, found = redact("number 1234 5678 9012 and 5123456789")
    assert not found


def test_two_identifiers_counted():
    _, found = redact("ABCDE1234F and FGHIJ5678K")
    assert found == {"PAN": 2}
