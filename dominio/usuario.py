import bcrypt

LARGO_MAXIMO_PASSWORD = 72  # bcrypt ignora lo que pasa de 72 bytes


class Usuario:
    """Usuario nuevo que se registra. Valida los datos y guarda la contraseña hasheada."""

    def __init__(self, email, password, nombre):
        self.validar_email(email)
        self.validar_password(password)
        self.validar_nombre(nombre)

        self.email = email.strip().lower()
        self.password = self.hashear_password(password)
        self.nombre = nombre

    @staticmethod
    def validar_email(email):
        if not email:
            raise ValueError("El email no puede estar vacío")
        if any(caracter.isspace() for caracter in email):
            raise ValueError("El email no puede contener espacios")
        if email.count("@") != 1:
            raise ValueError("El correo debe contener un @")
        usuario, _, dominio = email.partition("@")
        if not usuario or not dominio:
            raise ValueError("El email no es válido")
        if "." not in dominio:
            raise ValueError("El email debe tener un dominio válido como '.com' ")

    @staticmethod
    def validar_password(password):
        if not password or len(password) < 8:
            raise ValueError("La contraseña debe tener al menos 8 caracteres")
        if len(password.encode("utf-8")) > LARGO_MAXIMO_PASSWORD:
            raise ValueError(f"La contraseña no puede tener más de {LARGO_MAXIMO_PASSWORD} caracteres")
        if not Usuario.contiene_mayuscula(password):
            raise ValueError("La contraseña debe tener al menos una mayúscula")
        if not Usuario.contiene_simbolo(password):
            raise ValueError("La contraseña debe tener al menos un símbolo")

    @staticmethod
    def contiene_mayuscula(password):
        return any(caracter.isupper() for caracter in password)

    @staticmethod
    def contiene_simbolo(password):
        return any(not caracter.isalnum() for caracter in password)

    @staticmethod
    def validar_nombre(nombre):
        if not nombre or not nombre.strip():
            raise ValueError("El nombre no debe estar vacío")

    @staticmethod
    def hashear_password(password):
        return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    @staticmethod
    def verificar_password(password_plana, password_hasheada):
        return bcrypt.checkpw(password_plana.encode("utf-8"), password_hasheada.encode("utf-8"))
