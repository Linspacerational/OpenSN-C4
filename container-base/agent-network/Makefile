# Agent Network 构建脚本

build-all: build-light build-detect build-ground
	@echo "所有Agent镜像构建完成"

build-light:
	cd light-agent && make build

build-detect:
	cd detect-agent && make build

build-ground:
	cd ground-agent && make build

build-files: build-all
	cd light-agent && make build-file
	cd detect-agent && make build-file
	cd ground-agent && make build-file
	mkdir -p images
	mv light-agent/*.tar.gz images/
	mv detect-agent/*.tar.gz images/
	mv ground-agent/*.tar.gz images/

clean:
	-rm -rf images
	-sudo docker rmi light-agent detect-agent ground-agent 2>/dev/null

test-local:
	@echo "启动本地测试网络..."
	sudo docker network create agent-net 2>/dev/null || true
	sudo docker run -d --name ground --network agent-net -p 5005:5005 -p 5006:5006 \
		-e AGENT_ID=ground-1 ground-agent
	sudo docker run -d --name detect1 --network agent-net \
		-e AGENT_ID=detect-1 -e GROUND_AGENT_HOST=ground detect-agent
	sudo docker run -d --name light1 --network agent-net \
		-e AGENT_ID=light-1 -e DETECT_AGENT_HOST=detect1 light-agent
	sudo docker run -d --name light2 --network agent-net \
		-e AGENT_ID=light-2 -e DETECT_AGENT_HOST=detect1 light-agent
	@echo "测试网络已启动"
	@echo "监控面板: http://localhost:5006"

stop-local:
	-sudo docker stop ground detect1 light1 light2
	-sudo docker rm ground detect1 light1 light2
	-sudo docker network rm agent-net
