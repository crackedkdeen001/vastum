"""BE-MAIL-03 backoff schedule."""
import random
from datetime import timedelta

from app.services.email.backoff import BASE, CAP, MAX_ATTEMPTS, retry_delay


def test_be_mail_03_delay_doubles_with_jitter_in_the_upper_half():
    # Arrange
    rng = random.Random(1)

    # Act
    delays = [retry_delay(n, rng) for n in range(1, 6)]

    # Assert
    for attempt, delay in enumerate(delays, start=1):
        full = BASE * 2 ** (attempt - 1)
        assert full / 2 <= delay <= full


def test_be_mail_03_delay_is_capped_at_one_hour():
    # Arrange / Act
    delay = retry_delay(30, random.Random(2))

    # Assert
    assert CAP / 2 <= delay <= CAP == timedelta(hours=1)


def test_be_mail_03_retry_after_is_used_but_capped():
    # Arrange / Act
    short = retry_delay(1, random.Random(3), retry_after=90)
    huge = retry_delay(1, random.Random(3), retry_after=99_999)

    # Assert
    assert short == timedelta(seconds=90)
    assert huge == CAP


def test_be_mail_03_whole_schedule_fits_inside_the_invite_lifetime():
    # Arrange / Act
    worst_case = sum((min(CAP, BASE * 2 ** (n - 1))
                      for n in range(1, MAX_ATTEMPTS)), timedelta())

    # Assert
    assert MAX_ATTEMPTS == 10
    assert worst_case < timedelta(hours=6) < timedelta(days=7)
