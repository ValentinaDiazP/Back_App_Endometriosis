"""
Crea (o rehace) una usuaria de DEMOSTRACIÓN con plan Premium y ~95 días de
registros, para que los reportes y el PDF salgan con información.

Uso:
    python manage.py poblar_demo_premium

Solo toca a la usuaria 'demo_premium'. Se puede correr varias veces: borra
sus registros anteriores y los vuelve a crear.
"""
import random
from datetime import date, datetime, time, timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from sintomas.models import (
    Gamificacion,
    LocalizacionDolor,
    RegistroCiclo,
    RegistroEmocional,
    RegistroSintoma,
    SintomaAsociado,
)
from usuarios.models import PerfilUsuaria

USERNAME = 'demo_premium'
PASSWORD = 'Florecer2026!'
DIAS = 95

LOCALIZACIONES = ['Abdomen bajo', 'Pelvis', 'Espalda baja', 'Muslos']
ASOCIADOS = ['Fatiga', 'Náuseas', 'Hinchazón', 'Dolor de cabeza', 'Dolor al orinar']
MEDICACIONES = ['Ibuprofeno 400 mg', 'Naproxeno 500 mg', 'Hioscina']
OTROS_DOLORES = ['al orinar', 'en las relaciones sexuales', 'al evacuar']
NOTAS = [
    'Hoy me costó concentrarme por el dolor.',
    'Dormí mal y me sentí cansada todo el día.',
    'Día tranquilo, pude salir a caminar.',
    'Me sentí ansiosa antes de la cita médica.',
    'Con calor local se me calmó un poco.',
]


class Command(BaseCommand):
    help = 'Crea una usuaria demo Premium con ~95 días de datos para probar reportes y PDF.'

    @transaction.atomic
    def handle(self, *args, **options):
        rng = random.Random(2026)
        hoy = timezone.localdate()

        user, creada = User.objects.get_or_create(
            username=USERNAME, defaults={'first_name': 'Camila Demo'}
        )
        user.first_name = 'Camila Demo'
        user.set_password(PASSWORD)
        user.save()

        PerfilUsuaria.objects.update_or_create(
            usuario=user,
            defaults={
                'fecha_nacimiento': date(1996, 5, 14),
                'fecha_diagnostico': date(2023, 3, 10),
                'diagnostico': 'Endometriosis',
                'onboarding_completado': True,
                'plan': PerfilUsuaria.Plan.PREMIUM,
            },
        )

        # Limpia datos anteriores de esta usuaria demo.
        RegistroSintoma.objects.filter(usuario=user).delete()
        RegistroEmocional.objects.filter(usuario=user).delete()
        RegistroCiclo.objects.filter(usuario=user).delete()

        locs = [LocalizacionDolor.objects.get_or_create(nombre=n)[0] for n in LOCALIZACIONES]
        asoc = [SintomaAsociado.objects.get_or_create(nombre=n)[0] for n in ASOCIADOS]

        # Ciclos de 28 días, con regla de 5 días; el último termina hace unos días.
        inicio_ultimo = hoy - timedelta(days=9)
        inicios = [inicio_ultimo - timedelta(days=28 * k) for k in range(4)][::-1]
        for i in inicios:
            RegistroCiclo.objects.create(
                usuario=user,
                fecha_inicio=i,
                fecha_fin=i + timedelta(days=4),
                abundancia=rng.choice(['leve', 'moderada', 'abundante']),
            )

        def dia_del_ciclo(d):
            previos = [i for i in inicios if i <= d]
            return (d - previos[-1]).days if previos else 99

        n_sint = n_emo = 0
        for k in range(DIAS, -1, -1):
            d = hoy - timedelta(days=k)
            c = dia_del_ciclo(d)
            # Más dolor durante la regla y justo antes (días 24-27 del ciclo).
            if c <= 4:
                base = rng.randint(6, 9)
            elif c >= 24 or c in (5, 6):
                base = rng.randint(4, 7)
            else:
                base = rng.randint(1, 4)

            if rng.random() < 0.85:  # registra síntomas casi todos los días
                reg = RegistroSintoma.objects.create(
                    usuario=user,
                    intensidad_dolor=base,
                    observacion=rng.choice(NOTAS) if rng.random() < 0.3 else None,
                    otros_tipos_dolor=rng.choice(OTROS_DOLORES) if base >= 6 and rng.random() < 0.4 else None,
                    tomo_medicacion=base >= 5,
                    medicacion_detalle=rng.choice(MEDICACIONES) if base >= 5 else None,
                    alivio_medicacion=rng.choice(['algo', 'mucho', 'nada']) if base >= 5 else None,
                )
                reg.localizaciones.set(rng.sample(locs, k=rng.randint(1, 3)))
                reg.sintomas_asociados.set(rng.sample(asoc, k=rng.randint(0, 3)))
                hora = datetime.combine(d, time(rng.randint(7, 21), rng.randint(0, 59)))
                RegistroSintoma.objects.filter(pk=reg.pk).update(
                    fecha_hora=timezone.make_aware(hora)
                )
                n_sint += 1

            if rng.random() < 0.9:  # check-in emocional casi diario
                animo = max(1, min(5, 6 - (base + 1) // 2 + rng.choice([-1, 0, 0, 1])))
                e = RegistroEmocional.objects.create(
                    usuario=user,
                    estado_animo=animo,
                    energia=max(1, min(5, animo + rng.choice([-1, 0, 1]))),
                    horas_sueno=rng.randint(4, 6) if base >= 6 else rng.randint(6, 9),
                    descanso=max(1, min(5, animo + rng.choice([-1, 0, 1]))),
                    estres=max(1, min(5, 6 - animo + rng.choice([-1, 0, 1]))),
                    capacidad_dia='no_pude' if base >= 8 else ('poco' if base >= 6 else rng.choice(['casi_todo', 'todo'])),
                    nota_libre=rng.choice(NOTAS) if rng.random() < 0.25 else None,
                )
                RegistroEmocional.objects.filter(pk=e.pk).update(fecha=d)
                n_emo += 1

        Gamificacion.objects.update_or_create(
            usuario=user,
            defaults={
                'puntos_totales': 780,
                'racha_actual': 12,
                'racha_maxima': 21,
                'ultimo_dia_activo': hoy,
            },
        )

        self.stdout.write(self.style.SUCCESS(
            f'Usuaria demo lista: {n_sint} registros de síntomas, {n_emo} check-ins, 4 ciclos.'
        ))
        self.stdout.write(f'  usuario:    {USERNAME}')
        self.stdout.write(f'  contraseña: {PASSWORD}')
