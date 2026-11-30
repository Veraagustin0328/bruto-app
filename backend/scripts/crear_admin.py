"""
Crea el usuario admin (o le cambia la contraseña si ya existe).

    python -m scripts.crear_admin

Pide el mail, el nombre y la contraseña por consola. La contraseña nunca va
como argumento ni en el código: así no queda en el historial de PowerShell
ni en el log de Render.
"""
from getpass import getpass

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Rol, Usuario
from app.security import hashear_password

MINIMO = 8
MAXIMO = 72  # bcrypt no mira más de 72 bytes


def pedir_password() -> str | None:
    password = getpass(f"  Contraseña (mínimo {MINIMO}, no se ve mientras escribís): ")
    if len(password) < MINIMO:
        print(f"La contraseña tiene que tener al menos {MINIMO} caracteres.")
        return None
    if len(password.encode()) > MAXIMO:
        print(f"La contraseña es demasiado larga (máximo {MAXIMO} caracteres).")
        return None
    if getpass("  Repetila: ") != password:
        print("No coinciden.")
        return None
    return password


def main() -> int:
    print("Crear el usuario admin de BRUTO\n")
    email = input("  Email: ").strip().lower()
    if "@" not in email or len(email) < 5:
        print("Ese email no parece válido.")
        return 1

    with SessionLocal() as db:
        existente = db.scalar(select(Usuario).where(Usuario.email == email))
        if existente:
            print(f"\nYa existe un usuario con ese email ({existente.nombre}, rol {existente.rol.value}).")
            if input("  ¿Le cambio la contraseña y lo dejo como admin activo? (s/n): ").strip().lower() != "s":
                print("No cambié nada.")
                return 0
            password = pedir_password()
            if password is None:
                return 1
            existente.password_hash = hashear_password(password)
            existente.rol = Rol.admin
            existente.activo = True
            db.commit()
            print(f"Listo: {email} es admin y tiene la contraseña nueva.")
            return 0

        nombre = input("  Nombre (ej. Renzo): ").strip()
        if len(nombre) < 2:
            print("Poné un nombre de al menos 2 letras.")
            return 1
        password = pedir_password()
        if password is None:
            return 1
        db.add(Usuario(nombre=nombre, email=email, password_hash=hashear_password(password), rol=Rol.admin, activo=True))
        db.commit()
        print(f"Listo: admin {email} creado. Ya podés entrar en /panel/login.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
