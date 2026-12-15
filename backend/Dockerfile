# --- Этап 1: сборка jar с помощью Maven ---
FROM maven:3.9-eclipse-temurin-17 AS build
WORKDIR /build
# Сначала только pom.xml: зависимости кешируются и не качаются заново при изменении кода
COPY pom.xml .
RUN mvn -q dependency:go-offline
COPY src ./src
RUN mvn -q package -DskipTests

# --- Этап 2: лёгкий образ только с JRE ---
FROM eclipse-temurin:17-jre-alpine
WORKDIR /app
COPY --from=build /build/target/safecar-backend.jar app.jar
# База H2 будет лежать в /app/data (можно примонтировать volume)
RUN mkdir -p /app/data
EXPOSE 8080
ENTRYPOINT ["java", "-Xmx300m", "-jar", "app.jar"]
