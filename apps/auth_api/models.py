"""Comptes : un numéro de téléphone, un profil minimal, des codes OTP éphémères."""

from __future__ import annotations

import uuid

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models


class UserManager(BaseUserManager):
    def create_user(self, phone: str) -> "User":
        user = self.model(phone=phone)
        user.set_unusable_password()  # connexion par OTP uniquement
        user.save(using=self._db)
        return user


class User(AbstractBaseUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    phone = models.CharField(max_length=11, unique=True)  # 228XXXXXXXX
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    USERNAME_FIELD = "phone"
    objects = UserManager()

    class Meta:
        db_table = "users"
        constraints = [models.CheckConstraint(condition=models.Q(phone__regex=r"^228[79][0-9]{7}$"), name="users_phone_togo")]


class Profile(models.Model):
    """Le strict nécessaire (Loi n°2019-014) : prénom, quartier, parrainage."""

    user = models.OneToOneField(User, primary_key=True, on_delete=models.CASCADE, related_name="profile")
    first_name = models.CharField(max_length=30)
    neighborhood = models.CharField(max_length=60)
    member_no = models.IntegerField(unique=True)
    referral_code = models.CharField(max_length=20, unique=True)
    referred_by = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    founder = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "profiles"


class RefreshRotation(models.Model):
    """Rotation récente d'un refresh : permet de rendre le même couple si la réponse s'est perdue."""

    old_jti = models.CharField(max_length=255, primary_key=True)
    new_jti = models.CharField(max_length=255)
    access_jti = models.CharField(max_length=255)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    rotated_at = models.DateTimeField()

    class Meta:
        db_table = "refresh_rotations"


class OtpChallenge(models.Model):
    """Code à usage unique : seul son empreinte HMAC est gardée, effacée après usage."""

    phone = models.CharField(max_length=11, primary_key=True)
    code_hash = models.CharField(max_length=64)
    attempts = models.PositiveSmallIntegerField(default=0)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "otp_challenges"
