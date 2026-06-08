from retry import compute_delay


def retry_request(attempt: int) -> float:
    return compute_delay(attempt - 1)
