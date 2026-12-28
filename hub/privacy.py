def mask_email(email):
    """ayse@example.com -> a***@example.com"""
    local, sep, domain = (email or "").partition("@")
    if not sep:
        return "***" if email else ""
    return f"{local[:1]}***@{domain}"
