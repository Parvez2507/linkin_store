"""Server-side rules for every form. The API uses the same rules."""
from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import (BooleanField, EmailField, IntegerField, PasswordField, SelectField, StringField,
                     SubmitField, TextAreaField)
from wtforms.validators import (DataRequired, Email, EqualTo, InputRequired, Length,
                                NumberRange, Regexp, ValidationError)

from .models import ORDER_STATUSES, STATUS_LABELS

# Drawings available for products (files in static/img)
IMAGES = ["acoustic", "classical", "electric", "bass", "piano", "synth", "midi", "drumkit",
          "cajon", "snare", "strings", "picks", "headphones", "stand"]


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


class DeliveryForm(FlaskForm):
    full_name = text_field("Full name", 2, 80)
    phone = text_field("Phone, for example +998 90 123 45 67", 7, 20,
                       extra=[Regexp(r"^\+?[0-9 ()-]{7,20}$", message="Use digits only.")],
                       hint="Use digits only, for example +998 90 123 45 67.")
    city = text_field("City", 2, 60)
    address = text_field("Street, house, flat", 5, 200)
    submit = SubmitField("Save delivery details")


class CheckoutForm(DeliveryForm):
    card_number = text_field("Your card number", 16, 19,
                             extra=[Regexp(r"^[0-9 ]+$", message="Use digits only.")],
                             hint="Type the 16 digits of your card.")
    submit = SubmitField("Pay and place order")


class ReviewForm(FlaskForm):
    rating = SelectField("Rating", coerce=int,
                         choices=[(n, f"{n} out of 5") for n in (5, 4, 3, 2, 1)])
    comment = text_field("What did you think?", 5, 600, field=TextAreaField)
    submit = SubmitField("Post review")


class ProductForm(FlaskForm):
    name = text_field("Name", 2, 120)
    description = text_field("Description", 10, 2000, field=TextAreaField)
    price = IntegerField("Price in so'm",
                         validators=[InputRequired(), NumberRange(min=1, max=2_000_000_000)])
    stock = IntegerField("Stock", validators=[InputRequired(), NumberRange(min=0, max=100_000)])
    photo = FileField("Photo (JPG, PNG or WEBP, up to 5 MB)",
                      validators=[FileAllowed(["jpg", "jpeg", "png", "webp"],
                                              "Only JPG, PNG or WEBP.")])
    remove_photo = BooleanField("Remove the current photo")
    new_brand = StringField("New brand name", filters=[strip],
                            validators=[Length(max=50)])
    image = SelectField("Drawing (shown when there is no photo)", choices=[(f"{n}.svg", n.title()) for n in IMAGES])
    category_id = SelectField("Category", coerce=int)
    brand_id = SelectField("Brand", coerce=int)
    submit = SubmitField("Save product")

    def validate_new_brand(self, field):
        """A name is needed only when "New brand" is chosen in the brand list."""
        if self.brand_id.data == 0 and not field.data:
            raise ValidationError("Type the name of the new brand.")


class QuantityForm(FlaskForm):
    quantity = IntegerField("Quantity",
                            validators=[InputRequired(), NumberRange(min=1, max=99)])


class StatusForm(FlaskForm):
    status = SelectField("Status", choices=[(s, STATUS_LABELS[s]) for s in ORDER_STATUSES])


class EmptyForm(FlaskForm):
    """For buttons such as Delete: it only carries the CSRF token."""
