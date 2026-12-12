"""Server-side rules for every form. The API uses the same rules."""
from flask_wtf import FlaskForm
from wtforms import EmailField, PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, Email, EqualTo, Length, ValidationError


def strip(value):
    """Remove spaces at the start and end, so '   ' counts as empty."""
    return value.replace("\x00", "").strip() if isinstance(value, str) else value


def text_field(label, minimum, maximum, field=StringField, extra=(), hint=None):
    """hint: text the browser shows when a pattern does not match (client-side check)."""
    return field(label, filters=[strip],
                 validators=[DataRequired(), Length(min=minimum, max=maximum), *extra],
                 render_kw={"data-hint": hint} if hint else {})


# A short list of passwords that attackers try first
COMMON_PASSWORDS = {"12345678", "123456789", "1234567890", "password", "password1",
                    "qwerty123", "qwertyui", "11111111", "iloveyou", "admin123"}


def not_common(form, field):
    if field.data.lower() in COMMON_PASSWORDS:
        raise ValidationError("This password is too common. Choose another.")


class RegisterForm(FlaskForm):
    name = text_field("Your name", 2, 80)
    email = text_field("Email", 5, 120, field=EmailField, extra=[Email()])
    password = PasswordField("Password (at least 8 characters)",
                             validators=[DataRequired(), Length(min=8, max=128), not_common])
    confirm = PasswordField("Repeat password",
                            validators=[DataRequired(),
                                        EqualTo("password", "Passwords do not match.")])
    submit = SubmitField("Create account")


class LoginForm(FlaskForm):
    email = text_field("Email", 5, 120, field=EmailField, extra=[Email()])
    password = PasswordField("Password", validators=[DataRequired(), Length(max=128)])
    submit = SubmitField("Log in")
