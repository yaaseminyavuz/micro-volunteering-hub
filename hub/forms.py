from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone

from .models import MicroTask, SkillTag, TaskCompletion, TaskSkill, User, UserSkill
from .validators import SanitizedTextMixin


class RegisterForm(SanitizedTextMixin, UserCreationForm):
    """Kayıt formu. Yönetici rolü buradan seçilemez."""

    ALLOWED_ROLES = [User.Role.VOLUNTEER, User.Role.ORGANIZATION]
    sanitized_fields = {"first_name": 150, "last_name": 150, "organization_name": 150}

    email = forms.EmailField(required=True, label="E-posta")
    role = forms.ChoiceField(
        label="Hesap türü",
        choices=[(User.Role.VOLUNTEER, "Gönüllü - görevleri tamamlamak istiyorum"),
                 (User.Role.ORGANIZATION, "Kurum - görev yayınlamak istiyorum")],
        initial=User.Role.VOLUNTEER,
        widget=forms.RadioSelect,
    )
    organization_name = forms.CharField(
        label="Kurum adı", max_length=150, required=False,
        help_text="Yalnızca kurum hesapları için gereklidir.",
    )

    # Ön işaretli değildir (karanlık desen yok).
    privacy_consent = forms.BooleanField(label="Gizlilik bilgilendirmesini okudum ve kabul ediyorum")

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email", "role", "organization_name")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Kullanıcı adı"
        self.fields["first_name"].label = "Ad"
        self.fields["last_name"].label = "Soyad"
        self.fields["password1"].label = "Parola"
        self.fields["password2"].label = "Parola (tekrar)"

    def clean_role(self):
        role = self.cleaned_data.get("role")
        if role not in self.ALLOWED_ROLES:
            raise forms.ValidationError("Geçersiz hesap türü.")
        return role

    def clean_email(self):
        email = self.cleaned_data["email"].strip()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Bu e-posta adresiyle zaten bir hesap var.")
        return email

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("role") == User.Role.ORGANIZATION and not cleaned.get("organization_name", "").strip():
            self.add_error("organization_name", "Kurum hesabı için kurum adı zorunludur.")
        if cleaned.get("role") == User.Role.VOLUNTEER:
            cleaned["organization_name"] = ""
        return cleaned


class ProfileForm(SanitizedTextMixin, forms.ModelForm):
    sanitized_fields = {"first_name": 150, "last_name": 150, "organization_name": 150, "bio": 1000}

    skills = forms.ModelMultipleChoiceField(
        queryset=SkillTag.objects.all(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Yeteneklerin",
        help_text="Sana uygun görevleri önermek için kullanılır.",
    )

    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "organization_name", "bio")
        labels = {
            "first_name": "Ad",
            "last_name": "Soyad",
            "email": "E-posta",
            "organization_name": "Kurum adı",
            "bio": "Hakkında",
        }
        widgets = {"bio": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].required = True
        user = self.instance
        if user.is_volunteer:
            del self.fields["organization_name"]
            self.fields["skills"].initial = list(
                UserSkill.objects.filter(user=user).values_list("skill_id", flat=True)
            )
        else:
            del self.fields["skills"]
            if user.is_organization:
                self.fields["organization_name"].required = True
            else:
                del self.fields["organization_name"]

    def clean_email(self):
        email = self.cleaned_data["email"].strip()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Bu e-posta adresi başka bir hesapta kullanılıyor.")
        return email

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit and "skills" in self.fields:
            chosen = set(self.cleaned_data["skills"].values_list("pk", flat=True))
            UserSkill.objects.filter(user=user).exclude(skill_id__in=chosen).delete()
            existing = set(UserSkill.objects.filter(user=user).values_list("skill_id", flat=True))
            UserSkill.objects.bulk_create([UserSkill(user=user, skill_id=pk) for pk in chosen - existing])
        return user


class TaskForm(SanitizedTextMixin, forms.ModelForm):
    sanitized_fields = {"title": 200, "description": 2000, "task_content": 5000}

    skills = forms.ModelMultipleChoiceField(
        queryset=SkillTag.objects.all(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Gerekli yetenekler",
        help_text="Gönüllülerle eşleştirme bu yeteneklere göre yapılır.",
    )

    class Meta:
        model = MicroTask
        fields = (
            "title", "category", "description", "task_content",
            "estimated_minutes", "max_volunteers", "deadline", "status",
        )
        labels = {
            "title": "Görev başlığı",
            "category": "Kategori",
            "description": "Açıklama",
            "task_content": "Görev içeriği / üzerinde çalışılacak metin",
            "estimated_minutes": "Tahmini süre (dakika)",
            "max_volunteers": "En fazla gönüllü sayısı",
            "deadline": "Son tarih (isteğe bağlı)",
            "status": "Durum",
        }
        help_texts = {
            "description": "Görevin amacı ve gönüllüden ne beklediğin.",
            "task_content": "Çevrilecek, düzeltilecek veya doğrulanacak metni buraya yapıştırabilirsin.",
            "estimated_minutes": "Mikro görevler genellikle 5-15 dakika sürer.",
        }
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "task_content": forms.Textarea(attrs={"rows": 7}),
            "deadline": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].empty_label = "Kategori seçin"
        self.fields["category"].required = True
        if self.instance.pk:
            self.fields["skills"].initial = list(
                TaskSkill.objects.filter(task=self.instance).values_list("skill_id", flat=True)
            )

    def clean_estimated_minutes(self):
        minutes = self.cleaned_data["estimated_minutes"]
        if not 1 <= minutes <= 120:
            raise forms.ValidationError("Süre 1 ile 120 dakika arasında olmalıdır.")
        return minutes

    def clean_max_volunteers(self):
        count = self.cleaned_data["max_volunteers"]
        if not 1 <= count <= 500:
            raise forms.ValidationError("Gönüllü sayısı 1 ile 500 arasında olmalıdır.")
        return count

    def clean_deadline(self):
        deadline = self.cleaned_data.get("deadline")
        if deadline and deadline < timezone.localdate() and (not self.instance.pk or "deadline" in self.changed_data):
            raise forms.ValidationError("Son tarih geçmiş bir tarih olamaz.")
        return deadline

    def save_skills(self, task):
        chosen = set(self.cleaned_data["skills"].values_list("pk", flat=True))
        TaskSkill.objects.filter(task=task).exclude(skill_id__in=chosen).delete()
        existing = set(TaskSkill.objects.filter(task=task).values_list("skill_id", flat=True))
        TaskSkill.objects.bulk_create([TaskSkill(task=task, skill_id=pk) for pk in chosen - existing])


class SubmissionForm(SanitizedTextMixin, forms.ModelForm):
    sanitized_fields = {"submission_text": 5000}

    class Meta:
        model = TaskCompletion
        fields = ("submission_text",)
        labels = {"submission_text": "Katkın"}
        widgets = {
            "submission_text": forms.Textarea(
                attrs={"rows": 7, "placeholder": "Çeviriyi, düzeltilmiş metni veya notlarını buraya yaz..."}
            )
        }

    def clean_submission_text(self):
        text = self.cleaned_data["submission_text"].strip()
        if len(text) < 5:
            raise forms.ValidationError("Lütfen katkını biraz daha ayrıntılı yaz (en az 5 karakter).")
        return text


class ReviewForm(SanitizedTextMixin, forms.Form):
    sanitized_fields = {"feedback": 1000}

    DECISIONS = [("approve", "Onayla"), ("reject", "Reddet")]

    decision = forms.ChoiceField(choices=DECISIONS)
    feedback = forms.CharField(required=False, max_length=1000)

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("decision") == "reject" and not (cleaned.get("feedback") or "").strip():
            self.add_error("feedback", "Reddederken gönüllüye kısa bir gerekçe yazın.")
        return cleaned


class AccountDeleteForm(forms.Form):
    password = forms.CharField(label="Onaylamak için parolan", widget=forms.PasswordInput)

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_password(self):
        password = self.cleaned_data["password"]
        if not self.user.check_password(password):
            raise forms.ValidationError("Parola hatalı.")
        return password
