package kg.safecar;

import org.springframework.http.HttpStatusCode;

/**
 * Ошибка, которую мы хотим вернуть клиенту: HTTP-статус + текст.
 * GlobalExceptionHandler превращает её в ответ {"error":"текст"}.
 */
public class ApiException extends RuntimeException {

    private final HttpStatusCode status;

    public ApiException(HttpStatusCode status, String message) {
        super(message);
        this.status = status;
    }

    public HttpStatusCode getStatus() {
        return status;
    }
}
