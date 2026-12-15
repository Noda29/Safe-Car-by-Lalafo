package kg.safecar;

import java.util.function.Supplier;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.ByteArrayResource;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.client.BufferingClientHttpRequestFactory;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;

/**
 * HTTP-клиент к Python ML-сервису.
 * Тяжёлые запросы (detect, hash) ждём до 5 секунд, лёгкие (assess, health) — до 2 секунд.
 */
@Component
public class MlClient {

    private final RestClient slowClient; // таймаут 5 секунд
    private final RestClient fastClient; // таймаут 2 секунды
    private final ObjectMapper objectMapper;

    public MlClient(@Value("${ml.url}") String mlUrl, ObjectMapper objectMapper) {
        this.slowClient = createClient(mlUrl, 5000);
        this.fastClient = createClient(mlUrl, 2000);
        this.objectMapper = objectMapper;
    }

    private static RestClient createClient(String baseUrl, int timeoutMs) {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(timeoutMs);
        factory.setReadTimeout(timeoutMs);
        return RestClient.builder()
                .baseUrl(baseUrl)
                // Buffering: тело собирается целиком и отправляется с заголовком Content-Length
                // (без этого Spring шлёт его кусками — chunked, что понимают не все серверы)
                .requestFactory(new BufferingClientHttpRequestFactory(factory))
                .build();
    }

    public JsonNode health() {
        return call(() -> fastClient.get()
                .uri("/ml/health")
                .retrieve()
                .body(JsonNode.class));
    }

    public JsonNode detect(byte[] photo, String filename) {
        return sendFile("/ml/detect", photo, filename);
    }

    public JsonNode hash(byte[] photo, String filename) {
        return sendFile("/ml/hash", photo, filename);
    }

    public JsonNode assess(JsonNode request) {
        return call(() -> fastClient.post()
                .uri("/ml/assess")
                .contentType(MediaType.APPLICATION_JSON)
                .body(request)
                .retrieve()
                .body(JsonNode.class));
    }

    /** Отправляет фото как multipart-поле "file". Фото передаётся из памяти, на диск не пишется. */
    private JsonNode sendFile(String path, byte[] photo, String filename) {
        // ByteArrayResource по умолчанию без имени файла, а FastAPI требует имя у поля File,
        // поэтому переопределяем getFilename()
        ByteArrayResource filePart = new ByteArrayResource(photo) {
            @Override
            public String getFilename() {
                return filename;
            }
        };
        MultiValueMap<String, Object> form = new LinkedMultiValueMap<>();
        form.add("file", filePart);

        return call(() -> slowClient.post()
                .uri(path)
                .contentType(MediaType.MULTIPART_FORM_DATA)
                .body(form)
                .retrieve()
                .body(JsonNode.class));
    }

    /**
     * Выполняет запрос к ML и переводит его ошибки в наш формат:
     *  - ML ответил 400/413/422 {"detail":"..."} -> тот же статус и {"error":"..."}
     *  - ML недоступен, таймаут или другая ошибка -> 502
     */
    private JsonNode call(Supplier<JsonNode> request) {
        try {
            return request.get();
        } catch (HttpClientErrorException e) {
            int code = e.getStatusCode().value();
            if (code == 400 || code == 413 || code == 422) {
                throw new ApiException(e.getStatusCode(), readDetail(e.getResponseBodyAsString()));
            }
            throw mlUnavailable();
        } catch (RestClientException e) {
            // сюда попадают: нет соединения, таймаут, ошибка 5xx
            throw mlUnavailable();
        }
    }

    /** Достаёт поле "detail" из ответа FastAPI. */
    private String readDetail(String body) {
        try {
            JsonNode detail = objectMapper.readTree(body).get("detail");
            if (detail != null && detail.isTextual()) {
                return detail.asText();
            }
        } catch (Exception ignored) {
            // тело не JSON — вернём общий текст ниже
        }
        // У ошибки 422 FastAPI кладёт в "detail" список, а не строку
        return "Некорректные данные запроса";
    }

    private ApiException mlUnavailable() {
        return new ApiException(HttpStatus.BAD_GATEWAY, "Сервис распознавания недоступен");
    }
}
