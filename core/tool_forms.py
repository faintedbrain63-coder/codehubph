from django import forms

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_FILES = 10


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    widget = MultipleFileInput

    def clean(self, data, initial=None):
        items = data if isinstance(data, (list, tuple)) else [data]
        files = [super(MultipleFileField, self).clean(item, initial) for item in items]
        if len(files) > MAX_FILES:
            raise forms.ValidationError("Choose no more than 10 files.")
        if sum(file.size for file in files) > MAX_UPLOAD_BYTES:
            raise forms.ValidationError("Your files must total 20 MB or less.")
        return files


class DocumentToolForm(forms.Form):
    files = MultipleFileField(label="Choose your file", widget=MultipleFileInput(attrs={"class": "form-control", "accept": ".pdf,application/pdf"}))

    def __init__(self, *args, tool, **kwargs):
        super().__init__(*args, **kwargs)
        self.tool = tool
        slug = tool["slug"]
        if slug == "images-to-pdf":
            self.fields["files"].widget.attrs["accept"] = ".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
        if slug in ("merge-pdf", "images-to-pdf"):
            self.fields["files"].label = "Choose your files"
        else:
            self.fields["files"].widget.attrs.pop("multiple", None)
            self.fields["files"].widget.allow_multiple_selected = False
        if slug in ("split-pdf", "pdf-editor"):
            self.fields["pages"] = forms.CharField(label="Pages to keep, in order", required=slug == "split-pdf", max_length=500,
                help_text="For example: 1, 3-5, 2. Leave blank to keep all pages." if slug == "pdf-editor" else "For example: 1, 3-5, 2. Page numbers start at 1.",
                widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "1, 3-5, 2"}))
        if slug == "pdf-editor":
            self.fields.update({
                "rotation": forms.ChoiceField(label="Rotate output pages", choices=[("0", "No rotation"), ("90", "90° clockwise"), ("180", "180°"), ("270", "90° counterclockwise")], widget=forms.Select(attrs={"class": "form-select"})),
                "text": forms.CharField(label="Text to add (optional)", required=False, max_length=500, widget=forms.Textarea(attrs={"class": "form-control", "rows": 3, "placeholder": "Type a note, label or heading…"}), help_text="Adds an overlay; it does not replace or redact existing text. Latin characters only."),
                "text_page": forms.IntegerField(label="Add text to output page", min_value=0, max_value=100, initial=1, help_text="Use 0 for every output page.", widget=forms.NumberInput(attrs={"class": "form-control"})),
                "font_size": forms.IntegerField(label="Font size (pt)", min_value=8, max_value=72, initial=16, widget=forms.NumberInput(attrs={"class": "form-control"})),
                "x": forms.IntegerField(label="Left position (%)", min_value=0, max_value=90, initial=10, widget=forms.NumberInput(attrs={"class": "form-control"})),
                "y": forms.IntegerField(label="Top position (%)", min_value=0, max_value=90, initial=10, widget=forms.NumberInput(attrs={"class": "form-control"})),
                "color": forms.RegexField(label="Text color", regex=r"^#[0-9a-fA-F]{6}$", initial="#111827", widget=forms.TextInput(attrs={"type": "color", "class": "form-control form-control-color"})),
            })

    def clean_files(self):
        files = self.cleaned_data["files"]
        if self.tool["slug"] == "merge-pdf" and len(files) < 2:
            raise forms.ValidationError("Choose at least two PDFs to merge.")
        if self.tool["slug"] not in ("merge-pdf", "images-to-pdf") and len(files) != 1:
            raise forms.ValidationError("Choose one PDF for this tool.")
        return files

    def clean_text(self):
        text = self.cleaned_data["text"]
        try:
            text.encode("cp1252")
        except UnicodeEncodeError:
            raise forms.ValidationError("Text overlays currently support Latin characters only. Remove unsupported characters and try again.")
        if any(ord(char) < 32 and char not in "\n\r\t" for char in text):
            raise forms.ValidationError("Remove control characters from your text.")
        return text
