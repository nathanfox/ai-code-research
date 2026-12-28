FROM mcr.microsoft.com/dotnet/aspnet:8.0 AS r8
FROM mcr.microsoft.com/dotnet/aspnet:9.0 AS r9
FROM mcr.microsoft.com/dotnet/sdk:10.0 AS r10
FROM mcr.microsoft.com/dotnet/sdk:11.0
COPY --from=r8 /usr/share/dotnet/shared /usr/share/dotnet/shared
COPY --from=r9 /usr/share/dotnet/shared /usr/share/dotnet/shared
COPY --from=r10 /usr/share/dotnet/shared /usr/share/dotnet/shared
COPY --from=r10 /usr/share/dotnet/sdk /usr/share/dotnet/sdk
